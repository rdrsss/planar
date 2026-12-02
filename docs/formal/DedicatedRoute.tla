---------------------------- MODULE DedicatedRoute ----------------------------
(***************************************************************************)
(* Model (a) of TS-K7: the dedicated orchestrator route.                   *)
(*                                                                         *)
(* Spec sections modelled: TS-9.9, TS-24.10, TS-7.8, LAY-3.25, LAY-3.30.   *)
(* Plugin passages modelled (read only, at the base commit):               *)
(*   plugins/planar/references/loop.md, "The dedicated route", with       *)
(*     "Before the first orchestrator of a run", "Dispatch", "A return"   *)
(*     and "Stop requests (LAY-3.30)";                                     *)
(*   plugins/planar/references/hosts.md, "The parent's idioms" and         *)
(*     "Another session";                                                  *)
(*   plugins/planar/references/lifecycle.md, "Progress, handoff and last   *)
(*     observation" (the turn-end report);                                 *)
(*   plugins/planar/agents/orchestrator.md, the stop-request bullet;       *)
(*   plugins/planar/skills/run/SKILL.md, section 4.                        *)
(*                                                                         *)
(* One run, one task, at most two orchestrators (the first and one         *)
(* successor), one crash, one second session.                              *)
(*                                                                         *)
(* Design is one of:                                                       *)
(*   "current" the plugin as committed at the base of T-075;               *)
(*   "item2"   evidence item 2 before its fix: reconciliation reads a last *)
(*             turn with no terminal event as live, whatever the process;  *)
(*             it violates both CrashedEntryClosable and the temporal      *)
(*             property EntryClosedAfterStop;                              *)
(*   "item3"   evidence item 3 before its fix, both parts together (the    *)
(*             operator's answer folds item 4's timing half into item 3):  *)
(*             the orchestrator reads the stop request only before each    *)
(*             dispatch, not before an approval, and on a child            *)
(*             multi_agent_version other than v2 the parent appends no     *)
(*             stop request.                                               *)
(***************************************************************************)
EXTENDS Naturals, FiniteSets

CONSTANTS Design, MaxDisp, MaxCrash

ASSUME Design \in {"current", "item2", "item3"}
ASSUME MaxDisp \in Nat /\ MaxCrash \in Nat

Orchs == {1, 2}

VARIABLES
  orch,        \* host view of the orchestrator's process
  terminal,    \* whether its last turn has a terminal event in its rollout
  entry,       \* its run-status.md entry (LAY-3.25)
  ver,         \* the child multi_agent_version the host chose at the spawn
  rec,         \* the version the parent recorded in the entry
  stop,        \* the run's line in stop-request.md (LAY-3.30)
  oldReq,      \* a request left open by an earlier run
  disp,        \* dispatches made by orchestrators
  approved,    \* whether an orchestrator approved the task
  crashes,     \* crashes so far
  confirmed,   \* the operator confirmed the driver and children stopped
  turn,        \* the second session's turn
  unreported,  \* entries the second session closed and has not reported
  actAfter,    \* history: an orchestrator acted after a contradiction
  spawnStop    \* history: the request state when each orchestrator was spawned

vars == <<orch, terminal, entry, ver, rec, stop, oldReq, disp, approved,
          crashes, confirmed, turn, unreported, actAfter, spawnStop>>

Closed(o) == entry[o] \in {"closedRecords", "closedAbandon"}
Contradiction == \E p \in Orchs : rec[p] = "other"

TypeOK ==
  /\ orch \in [Orchs -> {"none", "live", "returned", "crashed"}]
  /\ terminal \in [Orchs -> BOOLEAN]
  /\ entry \in [Orchs -> {"none", "open", "closedRecords", "closedAbandon"}]
  /\ ver \in [Orchs -> {"unset", "v2", "other"}]
  /\ rec \in [Orchs -> {"unset", "v2", "other"}]
  /\ stop \in {"none", "open", "honoured"}
  /\ oldReq \in {"none", "open", "stale"}
  /\ disp \in 0..MaxDisp
  /\ approved \in BOOLEAN
  /\ crashes \in 0..MaxCrash
  /\ confirmed \in [Orchs -> BOOLEAN]
  /\ turn \in {"active", "ended"}
  /\ unreported \subseteq Orchs
  /\ actAfter \in BOOLEAN
  /\ spawnStop \in [Orchs -> {"none", "open", "honoured"}]

Init ==
  /\ orch = [o \in Orchs |-> "none"]
  /\ terminal = [o \in Orchs |-> FALSE]
  /\ entry = [o \in Orchs |-> "none"]
  /\ ver = [o \in Orchs |-> "unset"]
  /\ rec = [o \in Orchs |-> "unset"]
  /\ stop = "none"
  /\ oldReq \in {"none", "open"}
  /\ disp = 0
  /\ approved = FALSE
  /\ crashes = 0
  /\ confirmed = [o \in Orchs |-> FALSE]
  /\ turn = "active"
  /\ unreported = {}
  /\ actAfter = FALSE
  /\ spawnStop = [o \in Orchs |-> "none"]

(* The parent closes as stale a request an earlier run left open, before it
   dispatches the run's first orchestrator (loop.md, "Before the first
   orchestrator of a run"). *)
ParentCloseStale ==
  /\ oldReq = "open"
  /\ \A o \in Orchs : orch[o] = "none"
  /\ oldReq' = "stale"
  /\ UNCHANGED <<orch, terminal, entry, ver, rec, stop, disp, approved,
                 crashes, confirmed, turn, unreported, actAfter, spawnStop>>

(* The parent writes the entry and dispatches. The first orchestrator needs
   no earlier request open. A successor needs the first one's entry closed,
   no request for the run, and no recorded contradiction (loop.md,
   "Dispatch" and "A return"). *)
Spawn(o) ==
  /\ orch[o] = "none"
  /\ \/ o = 1 /\ \A p \in Orchs : orch[p] = "none"
     \/ o = 2 /\ orch[1] \in {"returned", "crashed"} /\ Closed(1)
              /\ rec[1] # "unset"
  /\ oldReq # "open"
  /\ stop = "none"
  /\ ~Contradiction
  /\ orch' = [orch EXCEPT ![o] = "live"]
  /\ entry' = [entry EXCEPT ![o] = "open"]
  /\ \E v \in {"v2", "other"} : ver' = [ver EXCEPT ![o] = v]
  /\ spawnStop' = [spawnStop EXCEPT ![o] = stop]
  /\ UNCHANGED <<terminal, rec, stop, oldReq, disp, approved, crashes,
                 confirmed, turn, unreported, actAfter>>

(* In one step the parent reads the child version, records it in the entry
   and, on a value other than v2, appends a stop request for the run
   (hosts.md, "The parent's idioms"). In "item3" it appends none. *)
ParentRecord(o) ==
  /\ orch[o] # "none"
  /\ rec[o] = "unset"
  /\ rec' = [rec EXCEPT ![o] = ver[o]]
  /\ stop' = IF ver[o] = "other" /\ Design # "item3" /\ stop = "none"
               THEN "open" ELSE stop
  /\ UNCHANGED <<orch, terminal, entry, ver, oldReq, disp, approved, crashes,
                 confirmed, turn, unreported, actAfter, spawnStop>>

(* An operator instruction or an amendment while the orchestrator is live. *)
OperatorStop ==
  /\ stop = "none"
  /\ \E o \in Orchs : orch[o] = "live"
  /\ stop' = "open"
  /\ UNCHANGED <<orch, terminal, entry, ver, rec, oldReq, disp, approved,
                 crashes, confirmed, turn, unreported, actAfter, spawnStop>>

(* A worker or reviewer dispatch: the file read and the dispatch are one
   step. An open request for the run stops it. *)
OrchDispatch(o) ==
  /\ orch[o] = "live"
  /\ stop # "open"
  /\ ~approved
  /\ disp < MaxDisp
  /\ disp' = disp + 1
  /\ actAfter' = (actAfter \/ Contradiction)
  /\ UNCHANGED <<orch, terminal, entry, ver, rec, stop, oldReq, approved,
                 crashes, confirmed, turn, unreported, spawnStop>>

(* An approval. The current design reads the file first and approves nothing
   under an open request; "item3" reads it only before a dispatch. *)
OrchApprove(o) ==
  /\ orch[o] = "live"
  /\ Design = "item3" \/ stop # "open"
  /\ ~approved
  /\ approved' = TRUE
  /\ actAfter' = (actAfter \/ Contradiction)
  /\ UNCHANGED <<orch, terminal, entry, ver, rec, stop, oldReq, disp,
                 crashes, confirmed, turn, unreported, spawnStop>>

OrchReturn(o) ==
  /\ orch[o] = "live"
  /\ orch' = [orch EXCEPT ![o] = "returned"]
  /\ terminal' = [terminal EXCEPT ![o] = TRUE]
  /\ UNCHANGED <<entry, ver, rec, stop, oldReq, disp, approved, crashes,
                 confirmed, turn, unreported, actAfter, spawnStop>>

(* A crash or cut-off leaves no terminal event in the rollout. *)
Crash(o) ==
  /\ orch[o] = "live"
  /\ crashes < MaxCrash
  /\ crashes' = crashes + 1
  /\ orch' = [orch EXCEPT ![o] = "crashed"]
  /\ UNCHANGED <<terminal, entry, ver, rec, stop, oldReq, disp, approved,
                 confirmed, turn, unreported, actAfter, spawnStop>>

(* The parent appends the honoured line once no orchestrator is live. *)
ParentHonour ==
  /\ stop = "open"
  /\ \A o \in Orchs : orch[o] # "live"
  /\ \E o \in Orchs : orch[o] # "none"
  /\ stop' = "honoured"
  /\ UNCHANGED <<orch, terminal, entry, ver, rec, oldReq, disp, approved,
                 crashes, confirmed, turn, unreported, actAfter, spawnStop>>

(* The operator confirms, truthfully, that the driver and its children have
   stopped (TS-24.5, PRD-R41). *)
OperatorConfirm(o) ==
  /\ orch[o] = "crashed"
  /\ ~confirmed[o]
  /\ confirmed' = [confirmed EXCEPT ![o] = TRUE]
  /\ UNCHANGED <<orch, terminal, entry, ver, rec, stop, oldReq, disp,
                 approved, crashes, turn, unreported, actAfter, spawnStop>>

(* Reconciliation of an open entry (loop.md, "Before the first orchestrator
   of a run"; hosts.md, "Another session"), by the parent or by a second
   session, that must be in an active turn:
     - a terminal event: closed from the task records;
     - no terminal event and a live process: left open (no step);
     - no terminal event and no live process: closed by an abandonment line
       after the operator's confirmation.
   In "item2" a last turn with no terminal event reads as live whatever the
   process, so the third case never happens.
   A session other than the parent that closes an entry owes a report. *)
Reconcile(s, o) ==
  /\ entry[o] = "open"
  /\ s = "second" => turn = "active"
  /\ \/ /\ terminal[o]
        /\ entry' = [entry EXCEPT ![o] = "closedRecords"]
     \/ /\ ~terminal[o]
        /\ orch[o] # "live"
        /\ Design # "item2"
        /\ confirmed[o]
        /\ entry' = [entry EXCEPT ![o] = "closedAbandon"]
  /\ unreported' = IF s = "second" THEN unreported \cup {o} ELSE unreported
  /\ UNCHANGED <<orch, terminal, ver, rec, stop, oldReq, disp, approved,
                 crashes, confirmed, turn, actAfter, spawnStop>>

(* A session reports the actual state before its turn ends (lifecycle.md,
   "Progress, handoff and last observation"). *)
SecondReport ==
  /\ turn = "active"
  /\ unreported # {}
  /\ unreported' = {}
  /\ UNCHANGED <<orch, terminal, entry, ver, rec, stop, oldReq, disp,
                 approved, crashes, confirmed, turn, actAfter, spawnStop>>

SecondEndTurn ==
  /\ turn = "active"
  /\ unreported = {}
  /\ turn' = "ended"
  /\ UNCHANGED <<orch, terminal, entry, ver, rec, stop, oldReq, disp,
                 approved, crashes, confirmed, unreported, actAfter, spawnStop>>

Next ==
  \/ ParentCloseStale
  \/ \E o \in Orchs : Spawn(o) \/ ParentRecord(o) \/ OrchDispatch(o)
                      \/ OrchApprove(o) \/ OrchReturn(o) \/ Crash(o)
                      \/ OperatorConfirm(o)
  \/ OperatorStop
  \/ ParentHonour
  \/ \E s \in {"parent", "second"}, o \in Orchs : Reconcile(s, o)
  \/ SecondReport
  \/ SecondEndTurn

(* Fairness, assumed only by EntryClosedAfterStop: weak fairness of the
   parent's reconciliation and of the operator's confirmation. *)
Fairness ==
  /\ WF_vars(\E o \in Orchs : Reconcile("parent", o))
  /\ \A o \in Orchs : WF_vars(OperatorConfirm(o))

Spec == Init /\ [][Next]_vars /\ Fairness

----------------------------------------------------------------------------
(* Safety properties, as invariants. *)

(* Item 3 (TS-24.10, "an exposed contradiction blocks further dispatch or
   approval"): once the parent has recorded a child version other than v2,
   no orchestrator of the run dispatches or approves. *)
NoActAfterContradiction == ~actAfter

(* Item 2, safety: no entry is closed by an abandonment line while its
   orchestrator's process is live (TS-7.8). *)
NoAbandonWhileLive ==
  \A o \in Orchs : entry[o] = "closedAbandon" => orch[o] # "live"

(* Item 2, safety, stated so that TLC names it: an entry whose orchestrator
   has crashed, with the operator's confirmation that it stopped, can still
   be closed, that is, a reconciliation step is enabled for it (TS-7.8). Where
   the pre-fix design reads a last turn with no terminal event as live, the
   entry stays open with no step that can close it. *)
CrashedEntryClosable ==
  \A o \in Orchs :
    (orch[o] = "crashed" /\ confirmed[o] /\ entry[o] = "open")
      => ENABLED Reconcile("parent", o)

(* Item 4, reply half (answer recorded under TS-K7 and TEST-I36): a session
   whose turn has ended has no unreported close of an entry it did not open. *)
ForeignCloseReported == turn = "ended" => unreported = {}

(* TS-9.9, LAY-3.30: no successor is dispatched while a request is open. *)
NoSuccessorWhileStopOpen == \A o \in Orchs : spawnStop[o] # "open"

OneLiveOrchestrator ==
  Cardinality({o \in Orchs : orch[o] = "live"}) <= 1

----------------------------------------------------------------------------
(* Liveness property, as a temporal property (item 2): an entry whose
   orchestrator has returned or crashed is eventually closed. An entry whose
   orchestrator stays live is rightly left open (TS-7.8). *)
EntryClosedAfterStop ==
  \A o \in Orchs :
    [](orch[o] \in {"returned", "crashed"} => <>Closed(o))
============================================================================
