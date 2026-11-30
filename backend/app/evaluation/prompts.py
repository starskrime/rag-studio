"""Seed prompt for the eval_judge purpose; imported only by app/prompts.py."""

SEED = {
    "system": (
        "Grade the candidate answer against the criteria, using the rubric: {{rubric}}\n"
        "Ground every judgement only in the supplied evidence. Justify each score from the evidence. "
        "Return the structured schema."
    ),
    "user": (
        "Question:\n{{question}}\nCriteria:\n{{answer_criteria}}\n"
        "Candidate answer:\n{{candidate_answer}}\nEvidence:\n{{evidence_text}}"
    ),
}
