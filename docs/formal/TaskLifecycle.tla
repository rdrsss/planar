---------------------------- MODULE TaskLifecycle ----------------------------
(***************************************************************************)
(* Model (b) of TS-K7: the task lifecycle.                                 *)
(*                                                                         *)
(* Spec sections modelled: TS-7.3, TS-7.6, TS-7.11, TS-24.5.               *)
(* Plugin passages modelled (read only, at the base commit):               *)
(*   plugins/planar/references/task-record.md, "Log", "States", "Files are *)
(*     the truth" and "Resume";                                            *)
(*   plugins/planar/references/lifecycle.md, "Ownership and dispatch";     *)
(*   plugins/planar/references/hosts.md, "Interrupted run and host         *)
(*     handoff";                                                           *)
(*   plugins/planar/references/loop.md, "At the start of every run" and    *)
(*     "Step 2. Start the task, or its next attempt".                      *)
(*                                                                         *)
(* One task. A driver dispatches one invocation at a time; each dispatch   *)
(* writes a start line, and the driver (or, after an interruption, the     *)
(* next driver) closes it by a step line or an abandonment line. A task has *)
(* three steps per attempt (worker, checks, review) and at most two        *)
(* attempts. The first driver may be interrupted once, leaving its         *)
(* children running; a second driver may start only after the operator     *)
(* confirms that the first driver and its children have stopped.           *)
(*                                                                         *)
(* Design has one value, "current": this model has no pre-fix variant.     *)
(***************************************************************************)
EXTENDS Naturals, FiniteSets

CONSTANTS Design, MaxInv, MaxCrash

ASSUME Design = "current"
ASSUME MaxInv \in Nat /\ MaxCrash \in Nat

Drivers == {1, 2}
Invs == 1..MaxInv
Steps == 1..3

VARIABLES
  inv,        \* each invocation's process: none, running, returned, crashed
  own,        \* the driver that dispatched it
  stepOf,     \* the step it ran
  attOf,      \* the attempt it ran in
  file,       \* its step file is complete
  start,      \* its start line and how it was closed
  n,          \* invocations used
  status,     \* each driver: idle, active, stopped
  confirmed,  \* the operator confirmed that driver and its children stopped
  attempt,    \* the task's current attempt
  phase,      \* running or approved
  crashes,    \* invocation crashes so far
  interrupts  \* driver interruptions so far

vars == <<inv, own, stepOf, attOf, file, start, n, status, confirmed, attempt,
          phase, crashes, interrupts>>

TypeOK ==
  /\ inv \in [Invs -> {"none", "running", "returned", "crashed"}]
  /\ own \in [Invs -> {0} \cup Drivers]
  /\ stepOf \in [Invs -> {0} \cup Steps]
  /\ attOf \in [Invs -> 0..2]
  /\ file \in [Invs -> BOOLEAN]
  /\ start \in [Invs -> {"none", "open", "closedStep", "closedAbandon"}]
  /\ n \in 0..MaxInv
  /\ status \in [Drivers -> {"idle", "active", "stopped"}]
  /\ confirmed \in [Drivers -> BOOLEAN]
  /\ attempt \in 1..2
  /\ phase \in {"running", "approved"}
  /\ crashes \in 0..MaxCrash
  /\ interrupts \in 0..1

Init ==
  /\ inv = [i \in Invs |-> "none"]
  /\ own = [i \in Invs |-> 0]
  /\ stepOf = [i \in Invs |-> 0]
  /\ attOf = [i \in Invs |-> 0]
  /\ file = [i \in Invs |-> FALSE]
  /\ start = [i \in Invs |-> "none"]
  /\ n = 0
  /\ status = [d \in Drivers |-> IF d = 1 THEN "active" ELSE "idle"]
  /\ confirmed = [d \in Drivers |-> FALSE]
  /\ attempt = 1
  /\ phase = "running"
  /\ crashes = 0
  /\ interrupts = 0

(* A step is done in an attempt when some invocation of it has a complete
   file. A start line, an incomplete file or a crashed invocation is never
   counted (task-record.md, "Files are the truth"). *)
DoneAt(k, a) == \E j \in Invs : file[j] /\ stepOf[j] = k /\ attOf[j] = a

NextStep ==
  CHOOSE k \in Steps : ~DoneAt(k, attempt) /\ \A m \in 1..(k - 1) : DoneAt(m, attempt)

(* The driver dispatches the step after the last complete one, serially, and
   only once every start of an earlier driver is closed (TS-7.3, TS-7.11). *)
Dispatch(d) ==
  /\ status[d] = "active"
  /\ phase = "running"
  /\ n < MaxInv
  /\ \E k \in Steps : ~DoneAt(k, attempt)
  /\ \A j \in Invs : inv[j] # "running"
  /\ \A j \in Invs : own[j] # d => start[j] # "open"
  /\ LET i == n + 1
         k == NextStep
     IN /\ inv' = [inv EXCEPT ![i] = "running"]
        /\ own' = [own EXCEPT ![i] = d]
        /\ stepOf' = [stepOf EXCEPT ![i] = k]
        /\ attOf' = [attOf EXCEPT ![i] = attempt]
        /\ start' = [start EXCEPT ![i] = "open"]
        /\ n' = i
  /\ UNCHANGED <<file, status, confirmed, attempt, phase, crashes, interrupts>>

(* The invocation returns with its step file complete. *)
Return(i) ==
  /\ inv[i] = "running"
  /\ inv' = [inv EXCEPT ![i] = "returned"]
  /\ file' = [file EXCEPT ![i] = TRUE]
  /\ UNCHANGED <<own, stepOf, attOf, start, n, status, confirmed, attempt,
                 phase, crashes, interrupts>>

(* The invocation is cut off; its step file stays incomplete. *)
CrashInv(i) ==
  /\ inv[i] = "running"
  /\ crashes < MaxCrash
  /\ crashes' = crashes + 1
  /\ inv' = [inv EXCEPT ![i] = "crashed"]
  /\ UNCHANGED <<own, stepOf, attOf, file, start, n, status, confirmed,
                 attempt, phase, interrupts>>

(* The record writer of driver d closes a start: when its own invocation
   returned or was given up, or, for an earlier driver's start, after that
   driver is confirmed stopped (TS-7.8, TS-24.5). A complete file closes it
   as a step line; otherwise it is an abandonment line, never backdated. *)
Close(d, i) ==
  /\ status[d] = "active"
  /\ start[i] = "open"
  /\ inv[i] \in {"returned", "crashed"}
  /\ own[i] = d \/ confirmed[own[i]]
  /\ start' = [start EXCEPT ![i] = IF file[i] THEN "closedStep" ELSE "closedAbandon"]
  /\ UNCHANGED <<inv, own, stepOf, attOf, file, n, status, confirmed, attempt,
                 phase, crashes, interrupts>>

(* The first driver is interrupted (usage limit, cancellation, process
   loss). Its children keep running. *)
DriverStop(d) ==
  /\ d = 1
  /\ status[d] = "active"
  /\ interrupts < 1
  /\ interrupts' = interrupts + 1
  /\ status' = [status EXCEPT ![d] = "stopped"]
  /\ UNCHANGED <<inv, own, stepOf, attOf, file, start, n, confirmed, attempt,
                 phase, crashes>>

(* The operator confirms, truthfully, that the driver and its children have
   stopped (TS-24.5). *)
OperatorConfirm(d) ==
  /\ status[d] = "stopped"
  /\ ~confirmed[d]
  /\ \A j \in Invs : own[j] = d => inv[j] # "running"
  /\ confirmed' = [confirmed EXCEPT ![d] = TRUE]
  /\ UNCHANGED <<inv, own, stepOf, attOf, file, start, n, status, attempt,
                 phase, crashes, interrupts>>

(* The next driver starts only after the confirmation. *)
StartDriver(d) ==
  /\ d = 2
  /\ status[d] = "idle"
  /\ status[1] = "stopped"
  /\ confirmed[1]
  /\ status' = [status EXCEPT ![d] = "active"]
  /\ UNCHANGED <<inv, own, stepOf, attOf, file, start, n, confirmed, attempt,
                 phase, crashes, interrupts>>

ReviewDone == DoneAt(3, attempt)

Approve(d) ==
  /\ status[d] = "active"
  /\ phase = "running"
  /\ ReviewDone
  /\ \A j \in Invs : start[j] # "open"
  /\ phase' = "approved"
  /\ UNCHANGED <<inv, own, stepOf, attOf, file, start, n, status, confirmed,
                 attempt, crashes, interrupts>>

NextAttempt(d) ==
  /\ status[d] = "active"
  /\ phase = "running"
  /\ ReviewDone
  /\ attempt < 2
  /\ \A j \in Invs : start[j] # "open"
  /\ attempt' = attempt + 1
  /\ UNCHANGED <<inv, own, stepOf, attOf, file, start, n, status, confirmed,
                 phase, crashes, interrupts>>

Next ==
  \/ \E d \in Drivers : Dispatch(d) \/ DriverStop(d) \/ OperatorConfirm(d)
                        \/ StartDriver(d) \/ Approve(d) \/ NextAttempt(d)
  \/ \E i \in Invs : Return(i) \/ CrashInv(i)
  \/ \E d \in Drivers, i \in Invs : Close(d, i)

(* Fairness, assumed only by EveryStartClosed: the host lets a running
   invocation finish or be cut off; the record writer closes a start when it
   can; the operator confirms; the next driver starts. *)
Fairness ==
  /\ WF_vars(\E i \in Invs : Return(i) \/ CrashInv(i))
  /\ \A d \in Drivers, i \in Invs : WF_vars(Close(d, i))
  /\ \A d \in Drivers : WF_vars(OperatorConfirm(d))
  /\ \A d \in Drivers : WF_vars(StartDriver(d))

Spec == Init /\ [][Next]_vars /\ Fairness

----------------------------------------------------------------------------
(* Safety properties, as invariants. *)

(* TS-7.11, TS-7.8: no start is closed as abandoned while its invocation is
   running, and none is closed by a step line without a complete file. *)
NoAbandonWhileRunning ==
  \A i \in Invs :
    /\ start[i] = "closedAbandon" => inv[i] # "running"
    /\ start[i] = "closedStep" => file[i]

(* TS-24.5, PRD-R41: at most one driver, with its children, drives the
   project at a time; the next driver is active only after the prior driver
   is confirmed stopped, and no child of the prior driver is then running. *)
OneDriver ==
  /\ ~(status[1] = "active" /\ status[2] = "active")
  /\ status[2] = "active" =>
       /\ status[1] = "stopped" /\ confirmed[1]
       /\ \A j \in Invs : own[j] = 1 => inv[j] # "running"

(* TS-7.3: a resumed driver continues from the step after the last one whose
   file is complete. Every dispatched step has every earlier step of its
   attempt complete, and no step of an attempt has two complete files, so a
   complete step is never run again. *)
ResumeFromLastComplete ==
  /\ \A i \in Invs :
       start[i] # "none" =>
         \A m \in 1..(stepOf[i] - 1) : DoneAt(m, attOf[i])
  /\ \A i, j \in Invs :
       (i # j /\ file[i] /\ file[j]) =>
         <<stepOf[i], attOf[i]>> # <<stepOf[j], attOf[j]>>

----------------------------------------------------------------------------
(* Liveness property, as a temporal property (TS-7.11): every start line is
   eventually closed. *)
EveryStartClosed ==
  \A i \in Invs : [](start[i] = "open" => <>(start[i] # "open"))
============================================================================
