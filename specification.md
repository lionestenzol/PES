# PES V2 — Detailed Canonical Database Specification
Draft 0.1 | Read with README.md and schema.sql.

## Component registry and proposed coverage
Each component is mapped to the original source sections or subsequent database decision. Mechanisms and physical storage are proposals. Parent and relationship references are in the canonical database.

### ROOT — PES V2
- Origin: original; source sections: 1, 2, 27, 28, 29, 3, 30
- Parent: none
- Know: Intent-to-evidence lifecycle
- Do: Govern transformation and preserve separations
- Produce: Auditable work and receipt
- Connect: See parent and next-step contract; explicit edge coverage pending.
- Stop: Unresolved system rules
- Next: Intake
- Storage: runs, system_versions
- Candidate mechanism: hybrid

### 0 — System and prompt architecture
- Origin: original; source sections: 24, 25, 26, 3
- Parent: PES-V2-DRAFT-01:ROOT
- Know: System components and contracts
- Do: Define cross-system control
- Produce: Versioned control definitions
- Connect: ROOT (cross_system_control)
- Stop: Unknown component contract
- Next: Applicable component
- Storage: components, prompt_index, rules
- Candidate mechanism: hybrid

### 0.1 — Master prompt architecture
- Origin: original; source sections: 24, 25, 26
- Parent: PES-V2-DRAFT-01:0
- Know: Component registry and control boundaries
- Do: Index intelligence needs across PES
- Produce: Master coverage index
- Connect: See parent and next-step contract; explicit edge coverage pending.
- Stop: Undefined role
- Next: Macro and micro index
- Storage: components, prompt_index
- Candidate mechanism: hybrid

### 0.2 — Macro prompts
- Origin: original; source sections: 24, 25, 26
- Parent: PES-V2-DRAFT-01:0
- Know: High-level component role
- Do: Specify cross-stage instructions
- Produce: Macro slots and versions
- Connect: See parent and next-step contract; explicit edge coverage pending.
- Stop: Undefined contract
- Next: Micro prompts
- Storage: prompt_index, prompt_versions
- Candidate mechanism: ai

### 0.3 — Micro prompts
- Origin: original; source sections: 24, 25, 26
- Parent: PES-V2-DRAFT-01:0
- Know: Specific bounded work
- Do: Specify atomic reasoning instructions
- Produce: Micro slots and versions
- Connect: See parent and next-step contract; explicit edge coverage pending.
- Stop: Undefined input/output
- Next: Applicable operation
- Storage: prompt_index, prompt_versions
- Candidate mechanism: ai

### 0.4 — Prompt index
- Origin: original; source sections: 25, 26
- Parent: PES-V2-DRAFT-01:0
- Know: Six coverage questions
- Do: Identify prompt or non-prompt mechanism
- Produce: Candidate index
- Connect: See parent and next-step contract; explicit edge coverage pending.
- Stop: Incomplete component coverage
- Next: Prompt decision
- Storage: prompt_index, v_component_coverage
- Candidate mechanism: hybrid

### 0.5 — Prompt hierarchy
- Origin: original; source sections: 24, 26
- Parent: PES-V2-DRAFT-01:0
- Know: Macro/micro scope
- Do: Relate parent and child slots
- Produce: Prompt hierarchy
- Connect: See parent and next-step contract; explicit edge coverage pending.
- Stop: Invalid parent
- Next: Prompt selection
- Storage: prompt_index
- Candidate mechanism: deterministic

### 0.6 — Prompt-to-component relationships
- Origin: original; source sections: 24, 26
- Parent: PES-V2-DRAFT-01:0
- Know: Component and slot identities
- Do: Associate instructions to components
- Produce: Component-slot mapping
- Connect: See parent and next-step contract; explicit edge coverage pending.
- Stop: Unknown component
- Next: Component invocation
- Storage: components, prompt_index
- Candidate mechanism: deterministic

### 0.7 — Prompt-to-ticket relationships
- Origin: original; source sections: 24, 26
- Parent: PES-V2-DRAFT-01:0
- Know: Ticket and prompt versions
- Do: Record prompt invocation context
- Produce: Traceable ticket prompt association
- Connect: See parent and next-step contract; explicit edge coverage pending.
- Stop: Unknown ticket or version
- Next: Ticket execution
- Storage: prompt_invocations
- Candidate mechanism: deterministic

### 0.8 — Prompt inputs
- Origin: original; source sections: 24, 25, 26
- Parent: PES-V2-DRAFT-01:0
- Know: Required context
- Do: Define and check inputs
- Produce: Input contract
- Connect: See parent and next-step contract; explicit edge coverage pending.
- Stop: Missing inputs
- Next: Prompt invocation
- Storage: prompt_index, prompt_versions
- Candidate mechanism: hybrid

### 0.9 — Prompt outputs
- Origin: original; source sections: 24, 25, 26
- Parent: PES-V2-DRAFT-01:0
- Know: Expected result
- Do: Define and validate outputs
- Produce: Output contract
- Connect: See parent and next-step contract; explicit edge coverage pending.
- Stop: Invalid output
- Next: Component gate
- Storage: prompt_index, prompt_versions
- Candidate mechanism: hybrid

### 0.10 — Prompt transitions
- Origin: original; source sections: 24, 26
- Parent: PES-V2-DRAFT-01:0
- Know: Next component and conditions
- Do: Associate control transitions
- Produce: Transition specification
- Connect: See parent and next-step contract; explicit edge coverage pending.
- Stop: No applicable transition
- Next: Next component
- Storage: component_links, prompt_index, transition_rules
- Candidate mechanism: hybrid

### 0.11 — Prompt rules
- Origin: original; source sections: 24, 26
- Parent: PES-V2-DRAFT-01:0
- Know: Applicable policy
- Do: Bind instruction to policy
- Produce: Rule coverage
- Connect: See parent and next-step contract; explicit edge coverage pending.
- Stop: Policy conflict
- Next: Prompt gate
- Storage: prompt_index, rules
- Candidate mechanism: hybrid

### 0.12 — Prompt gates
- Origin: original; source sections: 24, 26
- Parent: PES-V2-DRAFT-01:0
- Know: Required checks
- Do: Decide whether invocation may proceed
- Produce: Gate result
- Connect: See parent and next-step contract; explicit edge coverage pending.
- Stop: Failed required check
- Next: Invoke or stop
- Storage: prompt_index, validations
- Candidate mechanism: hybrid

### 0.13 — Prompt failure paths
- Origin: original; source sections: 24, 26
- Parent: PES-V2-DRAFT-01:0
- Know: Invalid invocation or output
- Do: Capture failure and route recovery
- Produce: Failure record
- Connect: See parent and next-step contract; explicit edge coverage pending.
- Stop: Unrecoverable failure
- Next: Troubleshooting
- Storage: failures, prompt_invocations
- Candidate mechanism: hybrid

### 0.14 — Complete A to Z prompt coverage
- Origin: original; source sections: 25, 26
- Parent: PES-V2-DRAFT-01:0
- Know: All component roles
- Do: Check coverage without blindly writing prompts
- Produce: Coverage report
- Connect: See parent and next-step contract; explicit edge coverage pending.
- Stop: Unmapped role
- Next: Review index
- Storage: prompt_index, v_component_coverage
- Candidate mechanism: hybrid

### 1 — Intake and validation
- Origin: original; source sections: 26, 3, 4
- Parent: PES-V2-DRAFT-01:ROOT
- Know: Raw input and starting state
- Do: Convert input to validated intent
- Produce: Validated intent or clarification
- Connect: See parent and next-step contract; explicit edge coverage pending.
- Stop: Missing required information
- Next: Knowledge and resources
- Storage: intake_messages, intents, validations
- Candidate mechanism: hybrid

### 1.1 — Conversational script
- Origin: original; source sections: 26, 4
- Parent: PES-V2-DRAFT-01:1
- Know: Conversation and missing fields
- Do: Select questions and gather input
- Produce: Intake messages and script context
- Connect: 1.2 (nominal_pipeline)
- Stop: Unanswered required question
- Next: Intent parsing
- Storage: intake_messages, scripts
- Candidate mechanism: hybrid

### 1.2 — Intention parsing
- Origin: original; source sections: 26, 4
- Parent: PES-V2-DRAFT-01:1
- Know: Raw message and constraints
- Do: Extract operational signal without invention
- Produce: Parsed intent
- Connect: 1.3 (nominal_pipeline)
- Stop: Ambiguous required goal
- Next: Intent sorting
- Storage: intent_items, intents
- Candidate mechanism: ai

### 1.3 — Intent sorting and binning
- Origin: original; source sections: 26, 4
- Parent: PES-V2-DRAFT-01:1
- Know: Parsed intents and categories
- Do: Separate compound or unrelated requests
- Produce: Categorized intents
- Connect: 1.4 (nominal_pipeline)
- Stop: Unclear grouping
- Next: Has and wants
- Storage: intent_categories, intents
- Candidate mechanism: hybrid

### 1.4 — What the person has
- Origin: original; source sections: 26, 4
- Parent: PES-V2-DRAFT-01:1
- Know: Stated existing assets and information
- Do: Record starting reality with provenance
- Produce: Has items
- Connect: 1.5 (nominal_pipeline)
- Stop: Unknown required asset
- Next: Intent comparison
- Storage: facts, intent_items, resources
- Candidate mechanism: hybrid

### 1.5 — What the person wants
- Origin: original; source sections: 26, 4
- Parent: PES-V2-DRAFT-01:1
- Know: Requested goal and boundaries
- Do: Capture desired state and requirements
- Produce: Want and requirement items
- Connect: 1.6 (nominal_pipeline)
- Stop: Missing required outcome
- Next: Intent comparison
- Storage: intent_items
- Candidate mechanism: ai

### 1.6 — Intent to has relationship
- Origin: original; source sections: 26, 4
- Parent: PES-V2-DRAFT-01:1
- Know: Has and want items
- Do: Compare availability against outcome
- Produce: Gap records
- Connect: 1.7 (nominal_pipeline)
- Stop: Unresolved conflict
- Next: Validation
- Storage: intent_comparisons
- Candidate mechanism: hybrid

### 1.7 — Validation gate
- Origin: original; source sections: 26, 4
- Parent: PES-V2-DRAFT-01:1
- Know: Required fields and baseline feasibility
- Do: Check intent and record decision
- Produce: Gate decision
- Connect: 1.1 (clarify_if_blocked), 2.1 (nominal_pipeline)
- Stop: Required check fails or unknown
- Next: Knowledge and resources or intake
- Storage: intent_items, intents, validations
- Candidate mechanism: hybrid

### 2 — Knowledge and resources
- Origin: original; source sections: 26, 3, 5, 6, 7, 8, 9
- Parent: PES-V2-DRAFT-01:ROOT
- Know: Validated intent
- Do: Establish relevant reality and prerequisites
- Produce: Context and dependency discovery
- Connect: See parent and next-step contract; explicit edge coverage pending.
- Stop: Insufficient reality or access
- Next: Structural planning
- Storage: prerequisites, run_context
- Candidate mechanism: hybrid

### 2.1 — Knowledge
- Origin: original; source sections: 26, 5
- Parent: PES-V2-DRAFT-01:2
- Know: Relevant facts and history
- Do: Retrieve and distinguish verified from asserted facts
- Produce: Context facts
- Connect: 2.2 (nominal_pipeline)
- Stop: Missing or disputed facts
- Next: Knowledge graph
- Storage: facts, run_context
- Candidate mechanism: hybrid

### 2.2 — Resources
- Origin: original; source sections: 26, 6
- Parent: PES-V2-DRAFT-01:2
- Know: Available capabilities and assets
- Do: Identify actual usable resources
- Produce: Resource records
- Connect: 2.3 (nominal_pipeline)
- Stop: Unavailable or unauthorized capability
- Next: Resource mapping
- Storage: resources, run_context
- Candidate mechanism: hybrid

### 2.3 — Resource mapping
- Origin: original; source sections: 26, 6
- Parent: PES-V2-DRAFT-01:2
- Know: Resource location, availability and purpose
- Do: Relate resources to work and prerequisites
- Produce: Mapped affordances
- Connect: 2.4 (nominal_pipeline)
- Stop: Missing permission or locator
- Next: Resource graph
- Storage: object_links, resources
- Candidate mechanism: hybrid

### 2.4 — Knowledge graph
- Origin: original; source sections: 26, 5
- Parent: PES-V2-DRAFT-01:2
- Know: Facts, entities and relationships
- Do: Expose knowledge topology
- Produce: Knowledge edges
- Connect: 2.5 (nominal_pipeline)
- Stop: Missing relationship evidence
- Next: Knowledge-resource relationship
- Storage: facts, object_links, v_knowledge_graph
- Candidate mechanism: hybrid

### 2.5 — Resource graph
- Origin: original; source sections: 26, 7
- Parent: PES-V2-DRAFT-01:2
- Know: Resources and resource connections
- Do: Expose resource topology
- Produce: Resource edges
- Connect: 2.6 (nominal_pipeline)
- Stop: Unknown resource dependency
- Next: Knowledge-resource relationship
- Storage: object_links, resources, v_resource_graph
- Candidate mechanism: hybrid

### 2.6 — Knowledge to resource relationship
- Origin: original; source sections: 26, 8
- Parent: PES-V2-DRAFT-01:2
- Know: Knowledge and resource graphs
- Do: Associate facts with available means
- Produce: Cross-domain edges
- Connect: 2.7 (nominal_pipeline)
- Stop: Missing capability
- Next: Dependency discovery
- Storage: object_links, run_context
- Candidate mechanism: hybrid

### 2.7 — Dependency discovery
- Origin: original; source sections: 26, 9
- Parent: PES-V2-DRAFT-01:2
- Know: Context and constraints
- Do: Identify missing prerequisites and conflicts
- Produce: Prerequisite matrix
- Connect: 3.1 (nominal_pipeline), 3.3 (informs_dependencies)
- Stop: Unresolved required prerequisite
- Next: List and dependency structuring
- Storage: prerequisites
- Candidate mechanism: hybrid

### 3 — Execution pipeline and structural evolution
- Origin: original; source sections: 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 26, 3
- Parent: PES-V2-DRAFT-01:ROOT
- Know: Validated intent and context
- Do: Structure work, execute, verify and update
- Produce: Completed or failed run and receipt
- Connect: See parent and next-step contract; explicit edge coverage pending.
- Stop: Blocked work or failed proof
- Next: Delivery or troubleshooting
- Storage: events, exports, plans, tickets
- Candidate mechanism: hybrid

### 3.1 — List
- Origin: original; source sections: 10, 26
- Parent: PES-V2-DRAFT-01:3
- Know: Intent and required items
- Do: Inventory actions, resources and outputs
- Produce: Flat work inventory
- Connect: 3.2 (nominal_pipeline)
- Stop: Missing required item
- Next: Tree
- Storage: v_work_list, work_items
- Candidate mechanism: hybrid

### 3.2 — Tree
- Origin: original; source sections: 10, 26
- Parent: PES-V2-DRAFT-01:3
- Know: Flat work inventory
- Do: Establish parent and child structure
- Produce: Hierarchy
- Connect: 3.3 (nominal_pipeline)
- Stop: Cycle or invalid parent
- Next: Dependencies
- Storage: v_work_tree, work_items
- Candidate mechanism: hybrid

### 3.3 — Dependencies
- Origin: original; source sections: 10, 26, 9
- Parent: PES-V2-DRAFT-01:3
- Know: Work and discovered conditions
- Do: Define prerequisite sequencing
- Produce: Directed dependency records
- Connect: 3.4 (nominal_pipeline)
- Stop: Cycle or unmet condition
- Next: Dependency graph
- Storage: prerequisites, work_dependencies
- Candidate mechanism: hybrid

### 3.4 — Dependency graph
- Origin: original; source sections: 10, 26
- Parent: PES-V2-DRAFT-01:3
- Know: Directed dependencies
- Do: Expose blocked and parallel paths
- Produce: Dependency projection
- Connect: 3.5 (nominal_pipeline)
- Stop: Invalid dependency topology
- Next: Graph
- Storage: v_dependency_graph
- Candidate mechanism: deterministic

### 3.5 — Graph
- Origin: original; source sections: 11, 26
- Parent: PES-V2-DRAFT-01:3
- Know: Work, resources, states and relationships
- Do: Expose multi-dimensional topology
- Produce: Graph projection
- Connect: 3.6 (nominal_pipeline)
- Stop: Unresolved relationship
- Next: BPMN
- Storage: object_links, objects, v_graph_edges
- Candidate mechanism: hybrid

### 3.6 — BPMN
- Origin: original; source sections: 12, 26
- Parent: PES-V2-DRAFT-01:3
- Know: Work topology and routing conditions
- Do: Define process flow and branches
- Produce: Process nodes and flows
- Connect: 3.7 (nominal_pipeline)
- Stop: Missing branch condition or invalid routing
- Next: Ticket generation
- Storage: process_flows, process_nodes, processes, v_process_routing
- Candidate mechanism: hybrid

### 3.7 — Ticket generation
- Origin: original; source sections: 13, 26
- Parent: PES-V2-DRAFT-01:3
- Know: Process and executable work
- Do: Create discrete contracts and dependencies
- Produce: Tickets
- Connect: 3.8 (nominal_pipeline)
- Stop: Missing operation or proof criteria
- Next: Ticket routing
- Storage: proof_requirements, ticket_dependencies, tickets
- Candidate mechanism: hybrid

### 3.8 — Ticket
- Origin: original; source sections: 14, 26
- Parent: PES-V2-DRAFT-01:3
- Know: Work, inputs, expected outputs and rules
- Do: Represent executable contract
- Produce: Ticket identity and contract
- Connect: 3.9 (nominal_pipeline)
- Stop: Invalid contract
- Next: Routing
- Storage: proof_requirements, tickets
- Candidate mechanism: hybrid

### 3.9 — Ticket routing
- Origin: original; source sections: 15, 26
- Parent: PES-V2-DRAFT-01:3
- Know: Executor capabilities and authorization
- Do: Assign compatible executor
- Produce: Assignment
- Connect: 3.10 (nominal_pipeline)
- Stop: No authorized capable executor
- Next: Ticket lifecycle
- Storage: assignments, executor_operations, executors, operations
- Candidate mechanism: hybrid

### 3.10 — Ticket lifecycle
- Origin: original; source sections: 16, 28
- Parent: PES-V2-DRAFT-01:3
- Know: Ticket state, evidence and dependencies
- Do: Apply allowed transitions
- Produce: State history
- Connect: 3.11 (nominal_pipeline)
- Stop: Invalid transition
- Next: Execution or proof
- Storage: state_transitions, tickets, transition_rules
- Candidate mechanism: deterministic

### 3.11 — Middle Box execution
- Origin: original; source sections: 17, 27
- Parent: PES-V2-DRAFT-01:3
- Know: Runnable ticket and handler
- Do: Perform bounded operation
- Produce: Execution attempt result
- Connect: 3.12 (nominal_pipeline), 3.15 (on_failure)
- Stop: Execution failure or uncertain outcome
- Next: Evidence and logs
- Storage: assignments, attempts, operations
- Candidate mechanism: hybrid

### 3.12 — Logs
- Origin: original; source sections: 19, 26
- Parent: PES-V2-DRAFT-01:3
- Know: Execution telemetry and object identity
- Do: Record events and history
- Produce: Event records
- Connect: 3.13 (nominal_pipeline), 3.14 (feeds_update)
- Stop: Logging failure
- Next: State update and audit
- Storage: attempts, events
- Candidate mechanism: deterministic

### 3.13 — Proof
- Origin: original; source sections: 18, 26
- Parent: PES-V2-DRAFT-01:3
- Know: Result and proof criteria
- Do: Validate evidence against requirement
- Produce: Proof checks
- Connect: 3.14 (accepted_proof), 3.14 (nominal_pipeline), 3.15 (on_rejected_proof)
- Stop: Failed or absent proof
- Next: Completion or troubleshooting
- Storage: artifacts, evidence, proof_checks, proof_requirements
- Candidate mechanism: hybrid

### 3.14 — Update
- Origin: original; source sections: 20, 26
- Parent: PES-V2-DRAFT-01:3
- Know: Accepted results and evidence
- Do: Apply state changes and reevaluate eligibility
- Produce: State update and eligible work
- Connect: 3.16 (nominal_pipeline), 3.9 (unlock_next_work)
- Stop: Conflict or failed commit
- Next: Next eligible work
- Storage: state_transitions, state_updates, v_eligible_tickets
- Candidate mechanism: deterministic

### 3.15 — Failure and troubleshooting
- Origin: original; source sections: 21, 26, 28
- Parent: PES-V2-DRAFT-01:3
- Know: Failure evidence and affected work
- Do: Create recovery intent and ticket, record resolution
- Produce: Recovery run and resolution
- Connect: 1.1 (reenter_intake)
- Stop: Retry limit or unresolved failure
- Next: Re-enter affected process
- Storage: failures, resolutions, runs, tickets
- Candidate mechanism: hybrid

### 3.16 — JSON payload
- Origin: original; source sections: 22, 26, 30
- Parent: PES-V2-DRAFT-01:3
- Know: Versioned run and audit records
- Do: Export complete lifecycle snapshot
- Produce: JSON receipt and hash
- Connect: See parent and next-step contract; explicit edge coverage pending.
- Stop: Incomplete export or missing evidence
- Next: Final output
- Storage: artifacts, events, exports
- Candidate mechanism: deterministic

### 4 — System-wide connections
- Origin: original; source sections: 23, 26, 3
- Parent: PES-V2-DRAFT-01:ROOT
- Know: All canonical identities and relationships
- Do: Maintain traceability across stages
- Produce: Connected operational record
- Connect: ROOT (cross_system_connections)
- Stop: Broken reference
- Next: Applicable component
- Storage: component_links, object_links, objects
- Candidate mechanism: deterministic

### 4.1 — Component identity
- Origin: original; source sections: 23, 26
- Parent: PES-V2-DRAFT-01:4
- Know: System version and component code
- Do: Assign stable identity
- Produce: Component record
- Connect: See parent and next-step contract; explicit edge coverage pending.
- Stop: Duplicate identity
- Next: Component relationships
- Storage: components
- Candidate mechanism: deterministic

### 4.2 — Component relationships
- Origin: original; source sections: 23, 26
- Parent: PES-V2-DRAFT-01:4
- Know: Component identities
- Do: Store typed relationships
- Produce: Component links
- Connect: See parent and next-step contract; explicit edge coverage pending.
- Stop: Unknown endpoint
- Next: Connected architecture
- Storage: component_links
- Candidate mechanism: deterministic

### 4.3 — Component location
- Origin: original; source sections: 23, 26
- Parent: PES-V2-DRAFT-01:4
- Know: Parent, code and implementation locator
- Do: Locate architectural and implemented component
- Produce: Location references
- Connect: See parent and next-step contract; explicit edge coverage pending.
- Stop: Unknown location
- Next: Component discovery
- Storage: components, implementation_refs, objects
- Candidate mechanism: deterministic

### 4.4 — Component connections
- Origin: original; source sections: 23, 26
- Parent: PES-V2-DRAFT-01:4
- Know: Components and interface contracts
- Do: Trace cross-system connections
- Produce: Connection graph
- Connect: See parent and next-step contract; explicit edge coverage pending.
- Stop: Unmapped connection
- Next: Applicable component
- Storage: component_links, storage_map
- Candidate mechanism: hybrid

### 4.5 — Ticket to dependency
- Origin: original; source sections: 23, 26
- Parent: PES-V2-DRAFT-01:4
- Know: Ticket and prerequisites
- Do: Connect ticket to predecessors
- Produce: Ticket dependency
- Connect: See parent and next-step contract; explicit edge coverage pending.
- Stop: Cycle or unmet predecessor
- Next: Eligibility
- Storage: ticket_dependencies, v_eligible_tickets
- Candidate mechanism: deterministic

### 4.6 — Ticket to graph
- Origin: original; source sections: 23, 26
- Parent: PES-V2-DRAFT-01:4
- Know: Ticket identity and linked objects
- Do: Include ticket in graph
- Produce: Ticket graph edges
- Connect: See parent and next-step contract; explicit edge coverage pending.
- Stop: Broken reference
- Next: Graph query
- Storage: object_links, objects, v_graph_edges
- Candidate mechanism: deterministic

### 4.7 — Ticket to log
- Origin: original; source sections: 23, 26
- Parent: PES-V2-DRAFT-01:4
- Know: Ticket identity and telemetry
- Do: Record traceable event
- Produce: Ticket log
- Connect: See parent and next-step contract; explicit edge coverage pending.
- Stop: Missing identity
- Next: Audit
- Storage: attempts, events
- Candidate mechanism: deterministic

### 4.8 — Log to update
- Origin: original; source sections: 23, 26
- Parent: PES-V2-DRAFT-01:4
- Know: Event and proposed change
- Do: Associate state update with event
- Produce: Update record
- Connect: See parent and next-step contract; explicit edge coverage pending.
- Stop: Missing event
- Next: State update
- Storage: events, state_updates
- Candidate mechanism: deterministic

### 4.9 — Update to knowledge
- Origin: original; source sections: 20, 23, 26
- Parent: PES-V2-DRAFT-01:4
- Know: Evidence and existing facts
- Do: Record revised knowledge with provenance
- Produce: Fact revision
- Connect: See parent and next-step contract; explicit edge coverage pending.
- Stop: Insufficient evidence
- Next: Knowledge query
- Storage: facts, state_updates
- Candidate mechanism: hybrid

### 4.10 — Update to resources
- Origin: original; source sections: 20, 23, 26
- Parent: PES-V2-DRAFT-01:4
- Know: Execution results and resource state
- Do: Update availability or attributes
- Produce: Resource update
- Connect: See parent and next-step contract; explicit edge coverage pending.
- Stop: Unconfirmed state
- Next: Resource query
- Storage: resources, state_updates
- Candidate mechanism: deterministic

### 4.11 — Update to graph
- Origin: original; source sections: 20, 23, 26
- Parent: PES-V2-DRAFT-01:4
- Know: Accepted relational changes
- Do: Update canonical edges
- Produce: Recomputed graph
- Connect: See parent and next-step contract; explicit edge coverage pending.
- Stop: Invalid relation
- Next: Graph query
- Storage: object_links, state_updates, v_graph_edges
- Candidate mechanism: deterministic

### 4.12 — Update to state
- Origin: original; source sections: 20, 23, 26
- Parent: PES-V2-DRAFT-01:4
- Know: Accepted change and previous state
- Do: Apply controlled transition
- Produce: Current state and history
- Connect: See parent and next-step contract; explicit edge coverage pending.
- Stop: Invalid transition
- Next: Dependency reevaluation
- Storage: runs, state_transitions, state_updates, tickets
- Candidate mechanism: deterministic

### 4.13 — State to dependencies
- Origin: original; source sections: 20, 23, 26
- Parent: PES-V2-DRAFT-01:4
- Know: Current states and dependency edges
- Do: Evaluate prerequisite satisfaction
- Produce: Eligibility conditions
- Connect: See parent and next-step contract; explicit edge coverage pending.
- Stop: Unmet dependency
- Next: Next work
- Storage: ticket_dependencies, v_eligible_tickets
- Candidate mechanism: deterministic

### 4.14 — Dependencies to next work
- Origin: original; source sections: 20, 23, 26
- Parent: PES-V2-DRAFT-01:4
- Know: Satisfied prerequisites
- Do: Expose eligible tickets
- Produce: Ready candidates
- Connect: See parent and next-step contract; explicit edge coverage pending.
- Stop: Unmet condition
- Next: Routing
- Storage: tickets, v_eligible_tickets
- Candidate mechanism: deterministic

### 4.15 — Failure to new ticket to intake
- Origin: original; source sections: 21, 23, 26
- Parent: PES-V2-DRAFT-01:4
- Know: Failure and affected ticket
- Do: Open structured recovery lifecycle
- Produce: Troubleshooting run and ticket
- Connect: See parent and next-step contract; explicit edge coverage pending.
- Stop: Unrecoverable failure
- Next: Intake
- Storage: failures, resolutions, runs
- Candidate mechanism: hybrid

### 4.16 — Execution lifecycle to JSON payload
- Origin: original; source sections: 22, 23, 26
- Parent: PES-V2-DRAFT-01:4
- Know: All run records and event boundary
- Do: Serialize lifecycle
- Produce: Receipt artifact
- Connect: See parent and next-step contract; explicit edge coverage pending.
- Stop: Missing record
- Next: Audit record
- Storage: artifacts, exports
- Candidate mechanism: deterministic

### 4.17 — JSON payload to audit record
- Origin: original; source sections: 22, 23, 26
- Parent: PES-V2-DRAFT-01:4
- Know: Receipt hash and source records
- Do: Preserve verifiable snapshot reference
- Produce: Audit export
- Connect: See parent and next-step contract; explicit edge coverage pending.
- Stop: Integrity mismatch
- Next: Audit query
- Storage: artifacts, events, exports
- Candidate mechanism: deterministic

### 4.18 — JSON payload to final output
- Origin: original; source sections: 22, 23, 26
- Parent: PES-V2-DRAFT-01:4
- Know: Verified result and receipt
- Do: Deliver portable result
- Produce: Final output
- Connect: See parent and next-step contract; explicit edge coverage pending.
- Stop: Unresolved failure or delivery error
- Next: End
- Storage: artifacts, exports
- Candidate mechanism: deterministic

### DB — Canonical database
- Origin: agreed_direction; source sections: 23, 27, 28, 29, D1
- Parent: PES-V2-DRAFT-01:ROOT
- Know: Architecture and operational state
- Do: Persist identities, relationships, rules and history
- Produce: Canonical records
- Connect: ROOT (canonical_storage)
- Stop: Integrity failure
- Next: All components
- Storage: objects, schema_migrations, system_versions
- Candidate mechanism: deterministic

## Physical field dictionary
Types, nullability, defaults and primary keys are derived from the actual SQLite schema. Refer to schema.sql for compound keys, CHECK constraints, indexes, triggers and view definitions.

### `schema_migrations`
| Field | Type | Required | Default | Key / reference |
|---|---|---|---|---|
| `version` | INTEGER | yes | — | PK 1  |
| `applied_at` | TEXT | yes | CURRENT_TIMESTAMP |  |
| `description` | TEXT | yes | — |  |

### `system_versions`
| Field | Type | Required | Default | Key / reference |
|---|---|---|---|---|
| `version_id` | TEXT | yes | — | PK 1  |
| `architecture_version` | TEXT | yes | — |  |
| `specification_version` | TEXT | yes | — |  |
| `status` | TEXT | yes | — |  |
| `parent_version_id` | TEXT | no | — | system_versions.(PK) |
| `created_at` | TEXT | yes | CURRENT_TIMESTAMP |  |

### `source_sections`
| Field | Type | Required | Default | Key / reference |
|---|---|---|---|---|
| `section_id` | TEXT | yes | — | PK 1  |
| `title` | TEXT | yes | — |  |
| `summary` | TEXT | yes | — |  |

### `components`
| Field | Type | Required | Default | Key / reference |
|---|---|---|---|---|
| `component_id` | TEXT | yes | — | PK 1  |
| `version_id` | TEXT | yes | — | system_versions.(PK) |
| `code` | TEXT | yes | — |  |
| `parent_id` | TEXT | no | — | components.(PK) |
| `name` | TEXT | yes | — |  |
| `purpose` | TEXT | yes | — |  |
| `needs_to_know` | TEXT | yes | — |  |
| `needs_to_do` | TEXT | yes | — |  |
| `produces` | TEXT | yes | — |  |
| `stop_conditions` | TEXT | yes | — |  |
| `next_step` | TEXT | yes | — |  |
| `origin` | TEXT | yes | — |  |

### `component_sources`
| Field | Type | Required | Default | Key / reference |
|---|---|---|---|---|
| `component_id` | TEXT | yes | — | PK 1 components.(PK) |
| `section_id` | TEXT | yes | — | PK 2 source_sections.(PK) |

### `component_links`
| Field | Type | Required | Default | Key / reference |
|---|---|---|---|---|
| `link_id` | INTEGER | yes | — | PK 1  |
| `from_id` | TEXT | yes | — | components.(PK) |
| `to_id` | TEXT | yes | — | components.(PK) |
| `relation` | TEXT | yes | — |  |

### `storage_map`
| Field | Type | Required | Default | Key / reference |
|---|---|---|---|---|
| `component_id` | TEXT | yes | — | PK 1 components.(PK) |
| `storage_name` | TEXT | yes | — | PK 2  |
| `role` | TEXT | yes | — |  |

### `rules`
| Field | Type | Required | Default | Key / reference |
|---|---|---|---|---|
| `rule_id` | TEXT | yes | — | PK 1  |
| `version_id` | TEXT | yes | — | system_versions.(PK) |
| `component_id` | TEXT | no | — | components.(PK) |
| `name` | TEXT | yes | — |  |
| `requirement` | TEXT | yes | — |  |
| `enforcement` | TEXT | yes | — |  |
| `status` | TEXT | yes | — |  |

### `prompt_index`
| Field | Type | Required | Default | Key / reference |
|---|---|---|---|---|
| `slot_id` | TEXT | yes | — | PK 1  |
| `component_id` | TEXT | yes | — | components.(PK) |
| `role` | TEXT | yes | — |  |
| `mechanism` | TEXT | yes | — |  |
| `required_inputs` | TEXT | yes | — |  |
| `expected_outputs` | TEXT | yes | — |  |
| `stop_conditions` | TEXT | yes | — |  |
| `next_step` | TEXT | yes | — |  |
| `parent_slot_id` | TEXT | no | — | prompt_index.(PK) |
| `status` | TEXT | yes | 'candidate' |  |

### `prompt_versions`
| Field | Type | Required | Default | Key / reference |
|---|---|---|---|---|
| `prompt_version_id` | TEXT | yes | — | PK 1  |
| `slot_id` | TEXT | yes | — | prompt_index.(PK) |
| `version_no` | INTEGER | yes | — |  |
| `body` | TEXT | yes | — |  |
| `input_schema_json` | TEXT | no | — |  |
| `output_schema_json` | TEXT | no | — |  |
| `status` | TEXT | yes | — |  |

### `implementation_refs`
| Field | Type | Required | Default | Key / reference |
|---|---|---|---|---|
| `ref_id` | TEXT | yes | — | PK 1  |
| `component_id` | TEXT | yes | — | components.(PK) |
| `kind` | TEXT | yes | — |  |
| `locator` | TEXT | yes | — |  |
| `revision` | TEXT | no | — |  |
| `verification_status` | TEXT | yes | 'unverified' |  |
| `notes` | TEXT | no | — |  |

### `transition_rules`
| Field | Type | Required | Default | Key / reference |
|---|---|---|---|---|
| `machine` | TEXT | yes | — | PK 1  |
| `from_state` | TEXT | yes | — | PK 2  |
| `to_state` | TEXT | yes | — | PK 3  |
| `guard_description` | TEXT | yes | — |  |

### `runs`
| Field | Type | Required | Default | Key / reference |
|---|---|---|---|---|
| `run_id` | TEXT | yes | — | PK 1  |
| `version_id` | TEXT | yes | — | system_versions.(PK) |
| `parent_run_id` | TEXT | no | — | runs.(PK) |
| `status` | TEXT | yes | 'intake' |  |
| `created_at` | TEXT | yes | CURRENT_TIMESTAMP |  |
| `finished_at` | TEXT | no | — |  |

### `objects`
| Field | Type | Required | Default | Key / reference |
|---|---|---|---|---|
| `object_id` | TEXT | yes | — | PK 1  |
| `object_type` | TEXT | yes | — |  |
| `run_id` | TEXT | no | — | runs.(PK) |
| `label` | TEXT | yes | — |  |
| `location` | TEXT | no | — |  |
| `created_at` | TEXT | yes | CURRENT_TIMESTAMP |  |

### `object_links`
| Field | Type | Required | Default | Key / reference |
|---|---|---|---|---|
| `link_id` | INTEGER | yes | — | PK 1  |
| `from_id` | TEXT | yes | — | objects.(PK) |
| `to_id` | TEXT | yes | — | objects.(PK) |
| `relation` | TEXT | yes | — |  |
| `context_run_id` | TEXT | no | — | runs.(PK) |
| `created_at` | TEXT | yes | CURRENT_TIMESTAMP |  |

### `intake_messages`
| Field | Type | Required | Default | Key / reference |
|---|---|---|---|---|
| `message_id` | TEXT | yes | — | PK 1  |
| `run_id` | TEXT | yes | — | runs.(PK) |
| `ordinal` | INTEGER | yes | — |  |
| `role` | TEXT | yes | — |  |
| `content` | TEXT | yes | — |  |
| `created_at` | TEXT | yes | CURRENT_TIMESTAMP |  |

### `scripts`
| Field | Type | Required | Default | Key / reference |
|---|---|---|---|---|
| `script_id` | TEXT | yes | — | PK 1  |
| `version_id` | TEXT | yes | — | system_versions.(PK) |
| `name` | TEXT | yes | — |  |
| `definition_json` | TEXT | yes | — |  |
| `status` | TEXT | yes | — |  |

### `intent_categories`
| Field | Type | Required | Default | Key / reference |
|---|---|---|---|---|
| `category_id` | TEXT | yes | — | PK 1  |
| `name` | TEXT | yes | — |  |
| `description` | TEXT | yes | — |  |

### `intents`
| Field | Type | Required | Default | Key / reference |
|---|---|---|---|---|
| `intent_id` | TEXT | yes | — | PK 1 objects.(PK) |
| `run_id` | TEXT | yes | — | runs.(PK) |
| `parent_intent_id` | TEXT | no | — | intents.(PK) |
| `source_message_id` | TEXT | yes | — | intake_messages.(PK) |
| `category_id` | TEXT | no | — | intent_categories.(PK) |
| `parsed_goal` | TEXT | yes | — |  |
| `status` | TEXT | yes | 'parsed' |  |
| `revision_no` | INTEGER | yes | 1 |  |
| `supersedes_id` | TEXT | no | — | intents.(PK) |

### `intent_items`
| Field | Type | Required | Default | Key / reference |
|---|---|---|---|---|
| `item_id` | TEXT | yes | — | PK 1  |
| `intent_id` | TEXT | yes | — | intents.(PK) |
| `kind` | TEXT | yes | — |  |
| `description` | TEXT | yes | — |  |
| `value_json` | TEXT | no | — |  |
| `required` | INTEGER | yes | 0 |  |
| `status` | TEXT | yes | — |  |
| `related_object_id` | TEXT | no | — | objects.(PK) |
| `source_message_id` | TEXT | no | — | intake_messages.(PK) |

### `intent_comparisons`
| Field | Type | Required | Default | Key / reference |
|---|---|---|---|---|
| `comparison_id` | TEXT | yes | — | PK 1  |
| `intent_id` | TEXT | yes | — | intents.(PK) |
| `want_item_id` | TEXT | yes | — | intent_items.(PK) |
| `has_item_id` | TEXT | no | — | intent_items.(PK) |
| `outcome` | TEXT | yes | — |  |
| `explanation` | TEXT | yes | — |  |

### `validations`
| Field | Type | Required | Default | Key / reference |
|---|---|---|---|---|
| `validation_id` | TEXT | yes | — | PK 1  |
| `intent_id` | TEXT | yes | — | intents.(PK) |
| `gate` | TEXT | yes | — |  |
| `check_name` | TEXT | yes | — |  |
| `result` | TEXT | yes | — |  |
| `evidence_json` | TEXT | no | — |  |
| `created_at` | TEXT | yes | CURRENT_TIMESTAMP |  |

### `facts`
| Field | Type | Required | Default | Key / reference |
|---|---|---|---|---|
| `fact_id` | TEXT | yes | — | PK 1 objects.(PK) |
| `subject_id` | TEXT | no | — | objects.(PK) |
| `predicate` | TEXT | yes | — |  |
| `value_json` | TEXT | yes | — |  |
| `source_ref` | TEXT | yes | — |  |
| `epistemic_status` | TEXT | yes | — |  |
| `supersedes_id` | TEXT | no | — | facts.(PK) |
| `observed_at` | TEXT | no | — |  |
| `recorded_at` | TEXT | yes | CURRENT_TIMESTAMP |  |

### `resources`
| Field | Type | Required | Default | Key / reference |
|---|---|---|---|---|
| `resource_id` | TEXT | yes | — | PK 1 objects.(PK) |
| `resource_type` | TEXT | yes | — |  |
| `locator` | TEXT | yes | — |  |
| `purpose` | TEXT | yes | — |  |
| `availability` | TEXT | yes | — |  |
| `authorization` | TEXT | yes | — |  |
| `credential_ref` | TEXT | no | — |  |
| `checked_at` | TEXT | no | — |  |

### `run_context`
| Field | Type | Required | Default | Key / reference |
|---|---|---|---|---|
| `context_id` | TEXT | yes | — | PK 1  |
| `run_id` | TEXT | yes | — | runs.(PK) |
| `object_id` | TEXT | yes | — | objects.(PK) |
| `snapshot_json` | TEXT | yes | — |  |
| `captured_at` | TEXT | yes | CURRENT_TIMESTAMP |  |

### `prerequisites`
| Field | Type | Required | Default | Key / reference |
|---|---|---|---|---|
| `prerequisite_id` | TEXT | yes | — | PK 1  |
| `run_id` | TEXT | yes | — | runs.(PK) |
| `description` | TEXT | yes | — |  |
| `related_object_id` | TEXT | no | — | objects.(PK) |
| `required` | INTEGER | yes | 1 |  |
| `status` | TEXT | yes | — |  |
| `source_ref` | TEXT | yes | — |  |
| `resolution_ref` | TEXT | no | — |  |

### `plans`
| Field | Type | Required | Default | Key / reference |
|---|---|---|---|---|
| `plan_id` | TEXT | yes | — | PK 1 objects.(PK) |
| `run_id` | TEXT | yes | — | runs.(PK) |
| `intent_id` | TEXT | yes | — | intents.(PK) |
| `revision_no` | INTEGER | yes | — |  |
| `supersedes_id` | TEXT | no | — | plans.(PK) |
| `status` | TEXT | yes | — |  |

### `work_items`
| Field | Type | Required | Default | Key / reference |
|---|---|---|---|---|
| `work_id` | TEXT | yes | — | PK 1 objects.(PK) |
| `plan_id` | TEXT | yes | — | plans.(PK) |
| `parent_work_id` | TEXT | no | — | work_items.work_id |
| `ordinal` | INTEGER | yes | — |  |
| `kind` | TEXT | yes | — |  |
| `description` | TEXT | yes | — |  |

### `work_dependencies`
| Field | Type | Required | Default | Key / reference |
|---|---|---|---|---|
| `plan_id` | TEXT | yes | — | plans.(PK) |
| `predecessor_id` | TEXT | yes | — | PK 1 work_items.work_id |
| `successor_id` | TEXT | yes | — | PK 2 work_items.work_id |
| `condition_description` | TEXT | yes | — |  |
| `prerequisite_id` | TEXT | no | — | prerequisites.(PK) |

### `processes`
| Field | Type | Required | Default | Key / reference |
|---|---|---|---|---|
| `process_id` | TEXT | yes | — | PK 1 objects.(PK) |
| `plan_id` | TEXT | yes | — | plans.(PK) |
| `notation` | TEXT | yes | 'bpmn_subset' |  |
| `revision_no` | INTEGER | yes | 1 |  |
| `status` | TEXT | yes | — |  |

### `process_nodes`
| Field | Type | Required | Default | Key / reference |
|---|---|---|---|---|
| `node_id` | TEXT | yes | — | PK 1 objects.(PK) |
| `process_id` | TEXT | yes | — | processes.(PK) |
| `work_id` | TEXT | no | — | work_items.(PK) |
| `kind` | TEXT | yes | — |  |
| `name` | TEXT | yes | — |  |

### `process_flows`
| Field | Type | Required | Default | Key / reference |
|---|---|---|---|---|
| `flow_id` | TEXT | yes | — | PK 1  |
| `process_id` | TEXT | yes | — | processes.(PK) |
| `from_node_id` | TEXT | yes | — | process_nodes.node_id |
| `to_node_id` | TEXT | yes | — | process_nodes.node_id |
| `condition_json` | TEXT | no | — |  |
| `is_default` | INTEGER | yes | 0 |  |

### `executors`
| Field | Type | Required | Default | Key / reference |
|---|---|---|---|---|
| `executor_id` | TEXT | yes | — | PK 1 objects.(PK) |
| `executor_class` | TEXT | yes | — |  |
| `endpoint_ref` | TEXT | yes | — |  |
| `enabled` | INTEGER | yes | 1 |  |

### `operations`
| Field | Type | Required | Default | Key / reference |
|---|---|---|---|---|
| `operation_id` | TEXT | yes | — | PK 1  |
| `name` | TEXT | yes | — |  |
| `handler_ref` | TEXT | yes | — |  |
| `input_schema_json` | TEXT | yes | — |  |
| `output_schema_json` | TEXT | yes | — |  |
| `deterministic` | INTEGER | yes | — |  |
| `version_no` | INTEGER | yes | — |  |

### `executor_operations`
| Field | Type | Required | Default | Key / reference |
|---|---|---|---|---|
| `executor_id` | TEXT | yes | — | PK 1 executors.(PK) |
| `operation_id` | TEXT | yes | — | PK 2 operations.(PK) |

### `tickets`
| Field | Type | Required | Default | Key / reference |
|---|---|---|---|---|
| `ticket_id` | TEXT | yes | — | PK 1 objects.(PK) |
| `run_id` | TEXT | yes | — | runs.(PK) |
| `plan_id` | TEXT | yes | — | plans.(PK) |
| `process_node_id` | TEXT | no | — | process_nodes.(PK) |
| `work_id` | TEXT | yes | — | work_items.(PK) |
| `operation_id` | TEXT | yes | — | operations.(PK) |
| `input_json` | TEXT | yes | — |  |
| `requirements_json` | TEXT | yes | — |  |
| `expected_output_json` | TEXT | yes | — |  |
| `destination_ref` | TEXT | yes | — |  |
| `idempotency_key` | TEXT | yes | — |  |
| `current_state` | TEXT | yes | 'created' |  |
| `created_at` | TEXT | yes | CURRENT_TIMESTAMP |  |

### `ticket_dependencies`
| Field | Type | Required | Default | Key / reference |
|---|---|---|---|---|
| `run_id` | TEXT | yes | — | runs.(PK) |
| `predecessor_id` | TEXT | yes | — | PK 1 tickets.ticket_id |
| `successor_id` | TEXT | yes | — | PK 2 tickets.ticket_id |

### `assignments`
| Field | Type | Required | Default | Key / reference |
|---|---|---|---|---|
| `assignment_id` | TEXT | yes | — | PK 1  |
| `ticket_id` | TEXT | yes | — | tickets.(PK) |
| `executor_id` | TEXT | yes | — | executors.(PK) |
| `assigned_at` | TEXT | yes | CURRENT_TIMESTAMP |  |
| `received_at` | TEXT | no | — |  |
| `status` | TEXT | yes | — |  |

### `attempts`
| Field | Type | Required | Default | Key / reference |
|---|---|---|---|---|
| `attempt_id` | TEXT | yes | — | PK 1 objects.(PK) |
| `ticket_id` | TEXT | yes | — | tickets.(PK) |
| `assignment_id` | TEXT | yes | — | assignments.(PK) |
| `attempt_no` | INTEGER | yes | — |  |
| `status` | TEXT | yes | — |  |
| `started_at` | TEXT | yes | CURRENT_TIMESTAMP |  |
| `finished_at` | TEXT | no | — |  |
| `result_json` | TEXT | no | — |  |
| `error_code` | TEXT | no | — |  |
| `stdout` | TEXT | no | — |  |
| `stderr` | TEXT | no | — |  |

### `artifacts`
| Field | Type | Required | Default | Key / reference |
|---|---|---|---|---|
| `artifact_id` | TEXT | yes | — | PK 1 objects.(PK) |
| `media_type` | TEXT | yes | — |  |
| `locator` | TEXT | no | — |  |
| `content_json` | TEXT | no | — |  |
| `sha256` | TEXT | yes | — |  |
| `created_at` | TEXT | yes | CURRENT_TIMESTAMP |  |

### `evidence`
| Field | Type | Required | Default | Key / reference |
|---|---|---|---|---|
| `evidence_id` | TEXT | yes | — | PK 1 objects.(PK) |
| `attempt_id` | TEXT | yes | — | attempts.(PK) |
| `artifact_id` | TEXT | no | — | artifacts.(PK) |
| `kind` | TEXT | yes | — |  |
| `payload_json` | TEXT | yes | — |  |
| `captured_at` | TEXT | yes | CURRENT_TIMESTAMP |  |

### `proof_requirements`
| Field | Type | Required | Default | Key / reference |
|---|---|---|---|---|
| `requirement_id` | TEXT | yes | — | PK 1  |
| `ticket_id` | TEXT | yes | — | tickets.(PK) |
| `description` | TEXT | yes | — |  |
| `validator_ref` | TEXT | yes | — |  |
| `criteria_json` | TEXT | yes | — |  |
| `required` | INTEGER | yes | 1 |  |

### `proof_checks`
| Field | Type | Required | Default | Key / reference |
|---|---|---|---|---|
| `check_id` | TEXT | yes | — | PK 1  |
| `requirement_id` | TEXT | yes | — | proof_requirements.(PK) |
| `attempt_id` | TEXT | yes | — | attempts.(PK) |
| `evidence_id` | TEXT | no | — | evidence.(PK) |
| `result` | TEXT | yes | — |  |
| `validator_ref` | TEXT | yes | — |  |
| `details_json` | TEXT | yes | — |  |
| `checked_at` | TEXT | yes | CURRENT_TIMESTAMP |  |

### `events`
| Field | Type | Required | Default | Key / reference |
|---|---|---|---|---|
| `event_id` | INTEGER | yes | — | PK 1  |
| `run_id` | TEXT | yes | — | runs.(PK) |
| `object_id` | TEXT | no | — | objects.(PK) |
| `event_type` | TEXT | yes | — |  |
| `actor_ref` | TEXT | yes | — |  |
| `data_json` | TEXT | yes | — |  |
| `occurred_at` | TEXT | yes | CURRENT_TIMESTAMP |  |

### `state_transitions`
| Field | Type | Required | Default | Key / reference |
|---|---|---|---|---|
| `transition_id` | INTEGER | yes | — | PK 1  |
| `event_id` | INTEGER | yes | — | events.(PK) |
| `machine` | TEXT | yes | — | transition_rules.machine |
| `object_ref` | TEXT | yes | — |  |
| `from_state` | TEXT | yes | — | transition_rules.from_state |
| `to_state` | TEXT | yes | — | transition_rules.to_state |

### `state_updates`
| Field | Type | Required | Default | Key / reference |
|---|---|---|---|---|
| `update_id` | TEXT | yes | — | PK 1  |
| `event_id` | INTEGER | yes | — | events.(PK) |
| `target_id` | TEXT | yes | — | objects.(PK) |
| `field_name` | TEXT | yes | — |  |
| `before_json` | TEXT | no | — |  |
| `after_json` | TEXT | yes | — |  |
| `applied_at` | TEXT | yes | CURRENT_TIMESTAMP |  |

### `failures`
| Field | Type | Required | Default | Key / reference |
|---|---|---|---|---|
| `failure_id` | TEXT | yes | — | PK 1 objects.(PK) |
| `run_id` | TEXT | yes | — | runs.(PK) |
| `affected_ticket_id` | TEXT | no | — | tickets.(PK) |
| `attempt_id` | TEXT | no | — | attempts.(PK) |
| `error_code` | TEXT | yes | — |  |
| `description` | TEXT | yes | — |  |
| `evidence_id` | TEXT | no | — | evidence.(PK) |
| `status` | TEXT | yes | — |  |

### `resolutions`
| Field | Type | Required | Default | Key / reference |
|---|---|---|---|---|
| `resolution_id` | TEXT | yes | — | PK 1  |
| `failure_id` | TEXT | yes | — | failures.(PK) |
| `troubleshooting_run_id` | TEXT | no | — | runs.(PK) |
| `troubleshooting_ticket_id` | TEXT | no | — | tickets.(PK) |
| `method` | TEXT | yes | — |  |
| `result_json` | TEXT | yes | — |  |
| `resolved_at` | TEXT | yes | CURRENT_TIMESTAMP |  |

### `exports`
| Field | Type | Required | Default | Key / reference |
|---|---|---|---|---|
| `export_id` | TEXT | yes | — | PK 1 objects.(PK) |
| `run_id` | TEXT | yes | — | runs.(PK) |
| `artifact_id` | TEXT | yes | — | artifacts.(PK) |
| `event_high_water` | INTEGER | no | — | events.(PK) |
| `export_kind` | TEXT | yes | — |  |
| `created_at` | TEXT | yes | CURRENT_TIMESTAMP |  |

### `prompt_invocations`
| Field | Type | Required | Default | Key / reference |
|---|---|---|---|---|
| `invocation_id` | TEXT | yes | — | PK 1  |
| `prompt_version_id` | TEXT | yes | — | prompt_versions.(PK) |
| `run_id` | TEXT | yes | — | runs.(PK) |
| `ticket_id` | TEXT | no | — | tickets.(PK) |
| `input_artifact_id` | TEXT | no | — | artifacts.(PK) |
| `output_artifact_id` | TEXT | no | — | artifacts.(PK) |
| `status` | TEXT | yes | — |  |
| `created_at` | TEXT | yes | CURRENT_TIMESTAMP |  |

## Derived views
| View | Function |
|---|---|
| `v_work_list` | Flat work inventory |
| `v_work_tree` | Recursive hierarchy |
| `v_dependency_graph` | Directed work and ticket edges |
| `v_graph_edges` | Broader relation projection |
| `v_knowledge_graph` | Fact-related edges; richer scope pending |
| `v_resource_graph` | Resource-related edges |
| `v_process_routing` | Process flow and conditions |
| `v_eligible_tickets` | Initial dependency and prerequisite eligibility |
| `v_component_coverage` | Storage, candidate prompts and verified implementation count |

## Rule registry
| ID | Status | Enforcement | Requirement |
|---|---|---|---|
| R01 | established | mixed | Missing required information stays explicit; no fabricated defaults. |
| R02 | established | mixed | Do not approve work before intent validation. |
| R03 | established | mixed | Availability and authorization must be distinguished. |
| R04 | established | runtime | Use deterministic handlers wherever possible. |
| R05 | established | mixed | Successful execution alone does not constitute completion. |
| R06 | established | mixed | Accepted changes feed state and dependency reevaluation. |
| R07 | established | mixed | Failures enter troubleshooting without erasing original history. |
| R08 | established | runtime | Export the lifecycle with evidence and final status. |
| R09 | established | mixed | Database holds authoritative state; JSON exchanges and snapshots are derived. |
| R10 | proposed | runtime | Use stable keys, reconcile unknown external outcomes before retrying. |
| R11 | proposed | mixed | Reject cycles in prerequisite graphs; process recovery loops are distinct. |
| R12 | proposed | mixed | Capture transitions and events transactionally; restrict mutation and protect backups. |
| R13 | proposed | runtime | Retry limits and escalation policies must be defined per operation. |
| R14 | proposed | runtime | Store credential references only; enforce permissions outside model context. |
| R15 | proposed | runtime | BPMN-inspired subset is not a full BPMN engine; define routing semantics before execution. |

## State transition registry
| Machine | From | To |
|---|---|---|
| run | executing | cancelled |
| run | executing | failed |
| run | executing | result |
| run | executing | troubleshooting |
| run | intake | cancelled |
| run | intake | failed |
| run | intake | parsed |
| run | parsed | cancelled |
| run | parsed | failed |
| run | parsed | validated |
| run | planned | cancelled |
| run | planned | failed |
| run | planned | structured |
| run | proof_check | cancelled |
| run | proof_check | completed |
| run | proof_check | failed |
| run | proof_check | troubleshooting |
| run | ready | cancelled |
| run | ready | executing |
| run | ready | failed |
| run | result | cancelled |
| run | result | failed |
| run | result | proof_check |
| run | structured | cancelled |
| run | structured | failed |
| run | structured | ticketed |
| run | ticketed | cancelled |
| run | ticketed | failed |
| run | ticketed | ready |
| run | troubleshooting | failed |
| run | troubleshooting | ready |
| run | validated | cancelled |
| run | validated | failed |
| run | validated | planned |
| ticket | blocked | ready |
| ticket | created | blocked |
| ticket | created | cancelled |
| ticket | created | ready |
| ticket | executed | cancelled |
| ticket | executed | failed |
| ticket | executed | proof_submitted |
| ticket | executing | cancelled |
| ticket | executing | executed |
| ticket | executing | failed |
| ticket | failed | ready |
| ticket | proof_checked | cancelled |
| ticket | proof_checked | completed |
| ticket | proof_checked | failed |
| ticket | proof_submitted | cancelled |
| ticket | proof_submitted | failed |
| ticket | proof_submitted | proof_checked |
| ticket | ready | blocked |
| ticket | ready | cancelled |
| ticket | ready | sent |
| ticket | received | cancelled |
| ticket | received | executing |
| ticket | received | failed |
| ticket | sent | cancelled |
| ticket | sent | failed |
| ticket | sent | received |
