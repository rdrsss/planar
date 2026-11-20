export const meta = {
  name: 'run-loop',
  description: 'Make the dispatches the Planar orchestrator names and hand their results back.'
};
// The exchange and the reply fields: references/loop.md, "Workflow handoff". agentType is the registered planar:<agent>.
const REPLY = {
  type: 'object',
  properties: {
    status: { type: 'string', enum: ['dispatch', 'done', 'stopped', 'question', 'refused'] },
    dispatches: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          task: { type: 'string' },
          role: { type: 'string' },
          focus: { type: 'string' },
          agentType: { type: 'string' },
          model: { type: 'string' },
          effort: { type: 'string' },
          packet: { type: 'string' },
          startRecord: { type: ['string', 'null'] },
          prompt: { type: 'string' }
        },
        required: ['task', 'role', 'agentType', 'prompt']
      }
    },
    task: { type: 'string' },
    step: { type: 'string' },
    question: { type: 'string' },
    reason: { type: 'string' }
  },
  required: ['status']
};

// A reply that does not match what its status needs is an incomplete step.
function matches(reply) {
  if (!reply || typeof reply !== 'object' || !REPLY.properties.status.enum.includes(reply.status)) return false;
  if (reply.status === 'dispatch') {
    const optional = (d, keys) => keys.every(k => d[k] === undefined || typeof d[k] === 'string');
    const entry = d => d && typeof d === 'object' &&
      ['task', 'role', 'agentType', 'prompt'].every(k => typeof d[k] === 'string') &&
      optional(d, ['model', 'effort', 'focus', 'packet']) &&
      (d.startRecord === undefined || d.startRecord === null || typeof d.startRecord === 'string');
    return Array.isArray(reply.dispatches) && reply.dispatches.length > 0 && reply.dispatches.every(entry);
  }
  if (reply.status === 'question') return typeof reply.task === 'string' && typeof reply.question === 'string';
  return true;
}

// One orchestrator call. A null, a thrown error and a reply that does not
// match the schema are each an incomplete step.
async function ask(n, results) {
  try {
    const reply = await agent(JSON.stringify({ context: args, call: n, results }), {
      ...args.driverOptions,
      agentType: 'planar:orchestrator',
      schema: REPLY,
      label: 'orchestrator ' + n
    });
    if (!matches(reply)) return { status: 'incomplete', call: n, reason: 'no reply that matches the schema' };
    return reply;
  } catch (e) {
    return { status: 'incomplete', call: n, reason: String(e && e.message ? e.message : e) };
  }
}

// All the named dispatches start together and all return before the next call.
// A dispatch that fails gives null.
async function dispatchAll(dispatches) {
  const done = await parallel(dispatches.map(d => async () => {
    const options = { agentType: d.agentType.startsWith('planar:') ? d.agentType : 'planar:' + d.agentType, label: d.role + ' ' + d.task };
    if (d.model) options.model = d.model;
    if (d.effort) options.effort = d.effort;
    try {
      const result = await agent(d.prompt, options);
      return { result: result === undefined ? null : result };
    } catch (e) {
      return { result: null, error: String(e && e.message ? e.message : e) };
    }
  }));
  return dispatches.map((d, i) => ({
    dispatch: d,
    result: done[i].result,
    ...(done[i].error === undefined ? {} : { error: done[i].error }),
    dispatchedAs: d.model || 'unavailable',
    dispatchedEffort: d.effort || 'unavailable'
  }));
}

let results = [];
for (let n = 1; ; n++) {
  const reply = await ask(n, results);
  if (reply.status !== 'dispatch') return reply;
  results = await dispatchAll(reply.dispatches);
}
