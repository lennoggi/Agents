import numpy as np
import json
import re

# ----------
# Parameters
# ----------
questions_file   = "questions.json"
answers_file     = "answers.json"
evaluations_file = "evaluations.json"


# =============================
# Routine classifying an answer
# =============================
def classify(answer):
    a = answer.strip().rstrip(".!").strip()

    if a == "NOT_FOUND":
        return "abstained"
    elif "NOT_FOUND" in a:
        return "mixed"  # NOT_FOUND plus other text
    elif re.fullmatch(r"(\[\d+\]\s*)+", a):
        return "citation_only"  # e.g. "[1]"
    else:
        return "answered"


# ==============================
# Routine "normalizing" a string
# ==============================
def normalize(s):
    # Remove Markdown formatting characters
    s = s.lower().replace("*", "").replace("`", "")

    # Collapse multiple consecutive whitespaces (spaces, tabs, newlines) into a
    # single space and trim leading/trailing spaces
    return re.sub(r"\s+", " ", s).strip()


# ===========================================================================
# Routine assigning a score to the answer based on how often the key facts
# appear in it (after proper "normalization" of the answer and the key facts)
# ===========================================================================
def key_fact_score(answer, key_facts):
    if key_facts:
        answer = normalize(answer)
        # Alternatives for a key fact should be separated by '|'
        return sum([any(normalize(alternative) in answer for alternative in key_fact.split("|")) for key_fact in key_facts]) / len(key_facts)
    else:
        return None


# =====
# Begin
# =====
with open(questions_file, encoding = "utf-8") as f:
    questions = {question["id"]: question for question in json.load(f)}

with open(evaluations_file, encoding = "utf-8") as f:
    evaluations = {evaluation["id"]: evaluation for evaluation in json.load(f)}

with open(answers_file, encoding = "utf-8") as f:
    answers = json.load(f)


# -------------
# Sanity checks
# -------------
for question in questions.values():
    if question["type"] != "unanswerable":
        score = key_fact_score(question["reference_answer"], question["key_facts"])
        if score != 1.0:
            print(f"WARNING ({question["id"]}): Reference answer scores {score:.2f} against its own key facts, should score exactly 1")

    for key_fact in question.get("key_facts", []):
        if normalize(key_fact) in normalize(question["question"]):
            print(f"WARNING ({question["id"]}): Key fact {key_fact!r} already appears in the question. Key facts should be related to the ANSWER rather than the question.")


# ----------------------------------------------------------------------------
# Read how many chunks were passed to the LLM (the `k` from the `hit@k` field)
# from the first evaluation
# ----------------------------------------------------------------------------
pattern = re.compile(r"^hit@(\d+)$")
top_k   = -1

for key in evaluations["q001"]:
    match = pattern.match(key)
    if match:
        top_k = int(match.group(1))  # Capture `k` from the "hit@k" string

if top_k < 0:
    raise RuntimeError(f"Couldn't find any \"hit@k\" (for whatever positive k) field in the first evaluation listed in '{evaluations_file}', please check the file")

if top_k == 1:
    raise RuntimeError(f"Could only find the \"hit@1\" field in the first evaluation listed in '{evaluations_file}', please check the file")

print(f"\nFound top_k={top_k} from the first evaluation listed in '{evaluations_file}'\n")


# ---------------------
# Score the LLM answers
# ---------------------
rows = []

for answer in answers:
    question = questions[answer["id"]]

    rows.append({
        "id":              answer["id"],
        "type":            question["type"],
        "answerable":      question["type"] != "unanswerable",
        f"hit@{top_k}":    evaluations[answer["id"]].get(f"hit@{top_k}"),  # None for unanswerable
        "rag_class":       classify(answer["answer_rag"]),
        "key_facts_rag":   key_fact_score(answer["answer_rag"],   question.get("key_facts", [])),
        "key_facts_norag": key_fact_score(answer["answer_norag"], question.get("key_facts", [])),
    })

# Sanity check: hit@{top_k} can only be None if the question is unanswerable
for row in rows:
    if row[f"hit@{top_k}"] is None and row["answerable"]:
        raise RuntimeError(f"Found hit@{top_k}=None for answerable question {row["id"]}")


header = f"{"id":<5}  {"type":<12}  {f"hit@{top_k}":<5}  {"RAG class":<13}  {"Key facts (RAG)":<15}  {"Key facts (no RAG)":<18}"
print(header)
print("-" * len(header))

fmt = lambda x: "-" if x is None else (f"{x:.2f}" if isinstance(x, float) else str(x))

for row in rows:
    print(f"{row["id"]:<5}  {row["type"]:<12}  {fmt(row[f"hit@{top_k}"]):>5}  {row["rag_class"]:<13}  {fmt(row["key_facts_rag"]):>15}  {fmt(row["key_facts_norag"]):>18}")

answerable_rows   = [row for row in rows if     row["answerable"]]
unanswerable_rows = [row for row in rows if not row["answerable"]]

print(f"\nAnswerable questions: {len(answerable_rows)}")

print(f"  answered               = {100.0*np.mean([row["rag_class"] == "answered"      for row in answerable_rows]):.2f}%")
print(f"  false abstention       = {100.0*np.mean([row["rag_class"] == "abstained"     for row in answerable_rows]):.2f}%")
print(f"  citation-only          = {100.0*np.mean([row["rag_class"] == "citation_only" for row in answerable_rows]):.2f}%")
print(f"  mixed                  = {100.0*np.mean([row["rag_class"] == "mixed"         for row in answerable_rows]):.2f}%")
print(f"  all key facts (RAG)    = {100.0*np.mean([row["key_facts_rag"]   == 1.0       for row in answerable_rows]):.2f}%")
print(f"  all key facts (no RAG) = {100.0*np.mean([row["key_facts_norag"] == 1.0       for row in answerable_rows]):.2f}%")

print(f"\nUnanswerable questions: {len(unanswerable_rows)}")
print(f"  correct abstention  = {100.0*np.mean([row["rag_class"] == "abstained" for row in unanswerable_rows]):.2f}%")
