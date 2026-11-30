------------------------------ MODULE SpecGate ------------------------------
(***************************************************************************)
(* Model (c) of TS-K7: amend, check, review and seal against the mid-run   *)
(* approval gate.                                                          *)
(*                                                                         *)
(* Spec sections modelled: TS-3.2, TS-11.5, TS-21.2, TS-21.3, TS-21.5,     *)
(* TS-21.6. TS-21.5 (an in-run answer is its own sign-off and adds no ID,  *)
(* so no check runs) needs no step of its own: it changes no ID and no     *)
(* digest comparison the model can tell apart from a sealed amendment.     *)
(* Plugin passages modelled (read only, at the base commit):               *)
(*   plugins/planar/skills/check/SKILL.md, "4. On a pass";                 *)
(*   plugins/planar/skills/review/SKILL.md, "1. Find the project and       *)
(*     require a passing check" and "7. An approved set that has been      *)
(*     amended";                                                           *)
(*   plugins/planar/references/conventions.md, "Spec check evidence";      *)
(*   plugins/planar/references/project.md, "The approval gate", "Digests"  *)
(*     and "Amending an approved spec set";                                *)
(*   plugins/planar/references/escalation.md, "Autonomy on" (the decider's *)
(*     task-entry amendment);                                              *)
(*   plugins/planar/references/loop.md, "At the start of every run",       *)
(*     item 3 (the digest comparison).                                     *)
(*                                                                         *)
(* An amendment edits the spec set (dirty against the sealed digests). A   *)
(* checker writes a report that embeds the check script's output. The      *)
(* report is genuine when that output was produced mechanically by running *)
(* the saved script, and not genuine otherwise (as check 57 was). The      *)
(* script reads ids.md as its baseline, so its output depends on ids.md    *)
(* and on the IDs in the spec set; a re-run is accepted when it matches    *)
(* the embedded output byte for byte.                                      *)
(*                                                                         *)
(* Design is one of:                                                       *)
(*   "current" the check skill re-runs the script before it updates        *)
(*             ids.md; the review skill re-runs only when the Report: line *)
(*             of ids.md does not name the report (TS-11.5);               *)
(*   "item1"   evidence item 1 before its fix: the check skill accepts on  *)
(*             the script comparison alone and updates ids.md, and the     *)
(*             review skill always re-runs the script, against the         *)
(*             updated ids.md.                                             *)
(* The decider's amendment (TS-21.6) leaves ids.md untouched and its driver *)
(* re-runs the script after the check and before sealing, in both designs. *)
(***************************************************************************)
EXTENDS Naturals

CONSTANTS Design, MaxRep, MaxUserAmend, MaxDeciderAmend, MaxFake, MaxRounds

ASSUME Design \in {"current", "item1"}
ASSUME MaxRep \in Nat /\ MaxUserAmend \in Nat /\ MaxDeciderAmend \in Nat
ASSUME MaxFake \in Nat /\ MaxRounds \in Nat

Reps == 1..MaxRep

VARIABLES
  specIds,       \* IDs in the spec set
  idsmd,         \* IDs in the ids.md baseline
  idsReport,     \* the report named by the Report: line of ids.md (0: none)
  checked,       \* spec_set.checked (0: none)
  nrep,          \* reports written
  gen,           \* each report: genuine or not
  base,          \* ids.md baseline when the report was written
  now,           \* IDs in the spec set when it was written
  st,            \* each report: none, fresh, accepted, rejected, refused
  dirty,         \* a spec file differs from its sealed digest
  pend,          \* the amendment in progress: none, user or decider
  startRep,      \* reports before the amendment began
  sealedWith,    \* the report that last sealed (0: none)
  nUser,         \* user amendments so far
  nDecider,      \* decider amendments so far
  fakes,         \* reports that are not genuine so far
  running,       \* a round is running
  rounds,        \* rounds started
  roundOnDirty,  \* history: a round started while the set was unsealed
  refusedGenuine \* history: a genuine pass was refused

vars == <<specIds, idsmd, idsReport, checked, nrep, gen, base, now, st, dirty,
          pend, startRep, sealedWith, nUser, nDecider, fakes, running, rounds,
          roundOnDirty, refusedGenuine>>

TypeOK ==
  /\ specIds \in 0..(MaxUserAmend + MaxDeciderAmend)
  /\ idsmd \in 0..(MaxUserAmend + MaxDeciderAmend)
  /\ idsReport \in 0..MaxRep
  /\ checked \in 0..MaxRep
  /\ nrep \in 0..MaxRep
  /\ gen \in [Reps -> BOOLEAN]
  /\ base \in [Reps -> 0..(MaxUserAmend + MaxDeciderAmend)]
  /\ now \in [Reps -> 0..(MaxUserAmend + MaxDeciderAmend)]
  /\ st \in [Reps -> {"none", "fresh", "accepted", "rejected", "refused"}]
  /\ dirty \in BOOLEAN
  /\ pend \in {"none", "user", "decider"}
  /\ (pend = "none") <=> ~dirty
  /\ startRep \in 0..MaxRep
  /\ sealedWith \in 0..MaxRep
  /\ nUser \in 0..MaxUserAmend
  /\ nDecider \in 0..MaxDeciderAmend
  /\ fakes \in 0..MaxFake
  /\ running \in BOOLEAN
  /\ rounds \in 0..MaxRounds
  /\ roundOnDirty \in BOOLEAN
  /\ refusedGenuine \in BOOLEAN

Init ==
  /\ specIds = 0 /\ idsmd = 0 /\ idsReport = 0 /\ checked = 0
  /\ nrep = 0
  /\ gen = [r \in Reps |-> FALSE]
  /\ base = [r \in Reps |-> 0]
  /\ now = [r \in Reps |-> 0]
  /\ st = [r \in Reps |-> "none"]
  /\ dirty = FALSE /\ pend = "none" /\ startRep = 0 /\ sealedWith = 0
  /\ nUser = 0 /\ nDecider = 0 /\ fakes = 0
  /\ running = FALSE /\ rounds = 0
  /\ roundOnDirty = FALSE /\ refusedGenuine = FALSE

(* An operator-authored amendment; it may add IDs (TS-21.3). *)
EditUser ==
  /\ pend = "none"
  /\ nUser < MaxUserAmend
  /\ \E adds \in {0, 1} : specIds' = specIds + adds
  /\ nUser' = nUser + 1
  /\ dirty' = TRUE /\ pend' = "user" /\ startRep' = nrep
  /\ UNCHANGED <<idsmd, idsReport, checked, nrep, gen, base, now, st,
                 sealedWith, nDecider, fakes, running, rounds, roundOnDirty,
                 refusedGenuine>>

(* A decider's amendment of a task entry; it adds no ID (TS-21.6). *)
EditDecider ==
  /\ pend = "none"
  /\ nDecider < MaxDeciderAmend
  /\ nDecider' = nDecider + 1
  /\ dirty' = TRUE /\ pend' = "decider" /\ startRep' = nrep
  /\ UNCHANGED <<specIds, idsmd, idsReport, checked, nrep, gen, base, now, st,
                 sealedWith, nUser, fakes, running, rounds, roundOnDirty,
                 refusedGenuine>>

(* The checker writes report n for the amendment, embedding the script's
   output. It records the baseline and the IDs the script saw. *)
WriteReport ==
  /\ pend # "none"
  /\ nrep < MaxRep
  /\ \A r \in Reps : st[r] # "fresh"
  /\ \E g \in BOOLEAN :
       /\ g \/ fakes < MaxFake
       /\ fakes' = IF g THEN fakes ELSE fakes + 1
       /\ gen' = [gen EXCEPT ![nrep + 1] = g]
  /\ nrep' = nrep + 1
  /\ base' = [base EXCEPT ![nrep + 1] = idsmd]
  /\ now' = [now EXCEPT ![nrep + 1] = specIds]
  /\ st' = [st EXCEPT ![nrep + 1] = "fresh"]
  /\ UNCHANGED <<specIds, idsmd, idsReport, checked, dirty, pend, startRep,
                 sealedWith, nUser, nDecider, running, rounds, roundOnDirty,
                 refusedGenuine>>

(* Re-running the saved script now gives the embedded output only for a
   genuine report, and only while ids.md and the spec set are as the checker
   saw them. *)
Match(r) == gen[r] /\ idsmd = base[r] /\ specIds = now[r]

(* The check skill (TS-11.5). Current: it re-runs the script before it
   updates ids.md, accepts only on a match, then updates ids.md and writes
   spec_set.checked. "item1": it accepts on the script comparison and
   updates ids.md without a re-run. *)
CheckSkill(r) ==
  /\ pend = "user"
  /\ st[r] = "fresh"
  /\ r > startRep
  /\ \/ /\ (Design = "item1" \/ Match(r))
        /\ st' = [st EXCEPT ![r] = "accepted"]
        /\ idsmd' = specIds
        /\ idsReport' = r
        /\ checked' = r
     \/ /\ Design = "current"
        /\ ~Match(r)
        /\ st' = [st EXCEPT ![r] = "rejected"]
        /\ UNCHANGED <<idsmd, idsReport, checked>>
  /\ UNCHANGED <<specIds, nrep, gen, base, now, dirty, pend, startRep,
                 sealedWith, nUser, nDecider, fakes, running, rounds,
                 roundOnDirty, refusedGenuine>>

(* The review skill with the operator's sign-off seals the amendment. It
   needs spec_set.checked to name an accepted report of this amendment.
   Current: it re-runs only when the Report: line of ids.md does not name
   the report. "item1": it always re-runs, against the updated ids.md. A
   mismatch refuses the pass. *)
ReviewSkill(r) ==
  /\ pend = "user"
  /\ ~running
  /\ st[r] = "accepted"
  /\ checked = r
  /\ r > startRep
  /\ LET needRerun == IF Design = "item1" THEN TRUE ELSE idsReport # r
     IN \/ /\ ~needRerun \/ Match(r)
           /\ dirty' = FALSE /\ pend' = "none" /\ sealedWith' = r
           /\ UNCHANGED <<st, refusedGenuine>>
        \/ /\ needRerun /\ ~Match(r)
           /\ st' = [st EXCEPT ![r] = "refused"]
           /\ refusedGenuine' = (refusedGenuine \/ gen[r])
           /\ UNCHANGED <<dirty, pend, sealedWith>>
  /\ UNCHANGED <<specIds, idsmd, idsReport, checked, nrep, gen, base, now,
                 startRep, nUser, nDecider, fakes, running, rounds,
                 roundOnDirty>>

(* The driver of a decider amendment re-runs the saved script after the
   check and before sealing, and seals only on a match; an evidence gap is
   treated as a fail, leaving the amendment unsealed. It touches neither
   ids.md nor spec_set.checked (TS-11.5, TS-21.6). *)
DeciderSeal(r) ==
  /\ pend = "decider"
  /\ ~running
  /\ st[r] = "fresh"
  /\ r > startRep
  /\ \/ /\ Match(r)
        /\ st' = [st EXCEPT ![r] = "accepted"]
        /\ dirty' = FALSE /\ pend' = "none" /\ sealedWith' = r
     \/ /\ ~Match(r)
        /\ st' = [st EXCEPT ![r] = "rejected"]
        /\ UNCHANGED <<dirty, pend, sealedWith>>
  /\ UNCHANGED <<specIds, idsmd, idsReport, checked, nrep, gen, base, now,
                 startRep, nUser, nDecider, fakes, running, rounds,
                 roundOnDirty, refusedGenuine>>

(* A run starts a round only when the digests match (TS-3.2, TS-21.2). An
   edit may land while a round runs; the round then ends at the next digest
   comparison. *)
StartRound ==
  /\ ~dirty
  /\ ~running
  /\ rounds < MaxRounds
  /\ running' = TRUE
  /\ rounds' = rounds + 1
  /\ roundOnDirty' = (roundOnDirty \/ dirty)
  /\ UNCHANGED <<specIds, idsmd, idsReport, checked, nrep, gen, base, now, st,
                 dirty, pend, startRep, sealedWith, nUser, nDecider, fakes,
                 refusedGenuine>>

EndRound ==
  /\ running
  /\ running' = FALSE
  /\ UNCHANGED <<specIds, idsmd, idsReport, checked, nrep, gen, base, now, st,
                 dirty, pend, startRep, sealedWith, nUser, nDecider, fakes,
                 rounds, roundOnDirty, refusedGenuine>>

Next ==
  \/ EditUser \/ EditDecider \/ WriteReport
  \/ \E r \in Reps : CheckSkill(r) \/ ReviewSkill(r) \/ DeciderSeal(r)
  \/ StartRound \/ EndRound

Spec == Init /\ [][Next]_vars

----------------------------------------------------------------------------
(* Safety properties, as invariants. *)

(* Item 1: no genuine pass, including one that adds IDs, is refused by a
   later accepting actor. *)
NoGenuinePassRefused == ~refusedGenuine

(* TS-11.5, TS-21.3, TS-21.6: nothing is sealed without a genuine report
   whose re-run was accepted. *)
SealedOnlyWithAcceptedEvidence ==
  sealedWith # 0 => gen[sealedWith] /\ st[sealedWith] = "accepted"

(* TS-3.2, TS-21.2: no round starts while a spec file differs from its sealed
   digest. *)
NoRoundOnUnsealedSet == ~roundOnDirty
============================================================================
