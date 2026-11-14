"""Seed data for the default developer task-document template.

This is a generic, organisation-neutral starting point. Admins can replace it
by publishing a new template version through the API; application code never
depends on these specific keys or titles.

Each section's `description` serves two readers:
  * the developer, as guidance when filling in a missing section;
  * the AI, as the definition of which content belongs under this heading.
Keep descriptions concrete about what belongs here and what does not.
"""

DEFAULT_TEMPLATE = {
    "code": "DEV-TASK-DOC",
    "name": "Developer Task Document",
    "category": "engineering",
    "description": (
        "Standard document for a development task. Can be written before the task "
        "(as a plan) or after it (as a record of what was done)."
    ),
    "version_number": "1.0",
}

DEFAULT_SECTIONS = [
    {
        "section_key": "task_overview",
        "title": "Task Overview",
        "is_required": True,
        "section_type": "text",
        "description": (
            "A short summary of the task in 2-5 sentences: what is being built or changed "
            "and why. Include the ticket or story ID and the task title if they are mentioned."
        ),
    },
    {
        "section_key": "background",
        "title": "Background and Problem Statement",
        "is_required": True,
        "section_type": "text",
        "description": (
            "The current situation and the problem, bug or business need that triggered "
            "the task, and who is affected by it. Not the solution."
        ),
    },
    {
        "section_key": "scope",
        "title": "Scope",
        "is_required": False,
        "section_type": "list",
        "description": (
            "What this task includes, and anything explicitly excluded or deferred "
            "(out of scope)."
        ),
    },
    {
        "section_key": "requirements",
        "title": "Requirements and Acceptance Criteria",
        "is_required": True,
        "section_type": "list",
        "description": (
            "Functional and non-functional requirements, and the conditions that must be "
            "true for the task to be considered complete."
        ),
    },
    {
        "section_key": "technical_approach",
        "title": "Technical Approach",
        "is_required": True,
        "section_type": "text",
        "description": (
            "The chosen design or solution: architecture, components, data flow, "
            "algorithms, and why this approach was chosen over alternatives."
        ),
    },
    {
        "section_key": "implementation_details",
        "title": "Implementation Details",
        "is_required": False,
        "section_type": "list",
        "description": (
            "Concrete changes: files, modules, classes, functions, API endpoints, database "
            "tables or configuration that were (or will be) added or modified."
        ),
    },
    {
        "section_key": "dependencies_impact",
        "title": "Dependencies and Impact",
        "is_required": False,
        "section_type": "text",
        "description": (
            "Other systems, services, teams or libraries this task depends on or affects, "
            "including breaking changes and backward-compatibility concerns."
        ),
    },
    {
        "section_key": "testing",
        "title": "Testing",
        "is_required": True,
        "section_type": "text",
        "description": (
            "How the change is or was verified: unit, integration and manual tests, "
            "test cases or scenarios, and their results."
        ),
    },
    {
        "section_key": "deployment",
        "title": "Deployment and Rollback",
        "is_required": False,
        "section_type": "text",
        "description": (
            "Steps, configuration, feature flags or database migrations needed to release "
            "the change, and how to roll it back if something goes wrong."
        ),
    },
    {
        "section_key": "risks",
        "title": "Risks and Known Issues",
        "is_required": False,
        "section_type": "list",
        "description": "Known limitations, open issues, risks and their mitigations.",
    },
    {
        "section_key": "references",
        "title": "References",
        "is_required": False,
        "section_type": "list",
        "description": (
            "Links or identifiers for related tickets, pull requests, designs, "
            "specifications or other documents."
        ),
    },
]
