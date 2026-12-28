import numpy as np
from sentence_transformers import SentenceTransformer
import httpx
import json

# ----------
# Parameters
# ----------
chunk_size    = 800
chunk_overlap = 100

corpus = (
    "corpus/corpus1.txt",
    "corpus/corpus2.txt",
    "corpus/corpus3.txt",
    "corpus/corpus4.txt",
    "corpus/corpus5.txt",
    "corpus/corpus6.txt",
    "corpus/corpus7.txt",
    "corpus/corpus8.txt",
    "corpus/corpus9.txt",
    "corpus/corpus10.txt",
    "corpus/corpus11.txt",
    "corpus/corpus12.txt",
    "corpus/corpus13.txt"
)

embedding_model_name = "BAAI/bge-small-en-v1.5"  # Creates 384-dimensional embedding vectors
vllm_model_name      = "/home/nlennoggi210076/.cache/huggingface/hub/models--Qwen--Qwen3-0.6B/snapshots/c1899de289a04d12100db370d81485cdf75e47ca"
vllm_url             = "http://localhost:8000/v1/chat/completions"

system_prompt_rag   = "Answer the question using ONLY the numbered passages. Cite the passages you used like [1]. If the passages do not contain the answer, reply exactly: NOT_FOUND."
system_prompt_norag = "Answer the question concisely."

temperature       = 0
max_tokens_answer = 300
enable_thinking   = False
request_timeout   = 120    # Seconds after which the request to the vLLM server will timeout

questions_file   = "questions.json"
evaluations_file = "evaluations.json"
answers_file     = "answers.json"

top_k        = 4   # Number of highest-scoring chunks to give the model as part of the prompt
nchunks_eval = 10  # Number of chunks used during the RAG evaluation
 


# ==============================================================================
# Routine checking overlap between a text chunk and a "gold span", i.e., a quote
# from the corpus associated with the question at hand
# ==============================================================================
def check_overlap(chunk, span):
    return (chunk["filename"] == span["file"] and
            chunk["start"] < span["end"] and
             span["start"] < chunk["end"])


# =======================================================================
# Routine retrieving the k corpus chunks that better fit a given question
# =======================================================================
def retrieve_chunks(question, model, embeddings, all_chunks, k):
    # Encode the question into a D-dimensional vector `q` using the SAME model
    # used to encode the corpus. Thus, D is also the length of each vector in
    # the corpus embedding.
    q = model.encode(question["question"], normalize_embeddings = True)

    # Matrix product: (#chunks, D) * D -> (#chunks)-dimensional vector
    # Each row in the `embeddings` matrix is a D-dimensional vector associated
    # with a corpus' chunk. The matrix product can be viewed as a list of dot
    # products, each computed between a given chunk and the question; the
    # higher this dot product ("score"), the closer the chunk is to the question
    # in meaning.
    # NOTE: Because all vectors are normalized, scores range in [-1,1]
    scores = embeddings @ q

    # Keep the first k scores
    # NOTE: Use `-scores` because np.argsort() sorts in ascending order
    top_k_indices = np.argsort(-scores)[:k]

    return [(all_chunks[i], float(scores[i])) for i in top_k_indices]


# ===========================
# Response generation routine
# ===========================
def generate(question, passages):
    if passages:
        # Make use of the corpus to retrieve info
        context = "\n\n".join(f"[{i}] {chunk["text"]}" for i, (chunk, score) in enumerate(passages, start = 1))
        user    = f"Passages:\n{context}\n\nQuestion: {question}"
        system  = system_prompt_rag
    else:
        # Answer without looking at the corpus
        user    = f"Question: {question}"
        system  = system_prompt_norag

    body = {
        "model":       vllm_model_name,
        "temperature": temperature,
        "max_tokens":  max_tokens_answer,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user",   "content": user},
        ],
        "chat_template_kwargs": {"enable_thinking": enable_thinking},
    }

    r = httpx.post(vllm_url, json = body, timeout = request_timeout)
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"]





# ******************************************************************************
# Begin
# ******************************************************************************

# ===============================
# 1. Split the corpus into chunks
# ===============================
print(f"Chunk size:   {chunk_size} characters")
print(f"Overlap size: {chunk_overlap} characters")

all_chunks = []

for file in corpus:
    with open(file, "r", encoding="utf-8") as f:
        text     = f.read()
        len_text = len(text)
        start    = 0
        chunks   = []

        while start < len_text:
            end = min(start + chunk_size, len_text)
            chunks.append({
                "filename": f.name,
                "start":    start,
                "end":      end,
                "text":     text[start:end]
            })

            if end == len_text: break
            start = end - chunk_overlap

        all_chunks += chunks
        print(f"{f.name}: {len_text} characters, {len(chunks)} chunks")

print(f"Total chunks: {len(all_chunks)}")


# ========================================
# 2. Create an embedding out of each chunk
# ========================================
# Each chunk is split into tokens and each token is converted into a vector.
# Then, all of those vectors are "condensed" into a single D-dimensional vector,
# where D depends on the embedding model chosen.
model = SentenceTransformer(embedding_model_name)

embeddings = model.encode(
    [chunk["text"] for chunk in all_chunks],
    normalize_embeddings = True,
    show_progress_bar    = True
)

print(f"Embeddings shape: {embeddings.shape}")


# =============================================================================
# 3. Read the evaluation questions from file and produce retrieval metrics: did
#    we fetch the right chunks to answer the question at hand?
# =============================================================================
with open(questions_file, "r", encoding = "utf-8") as f:
    questions = json.load(f)

print(f"RAG evaluation questions read from file '{questions_file}'")

# ----------------------------------------------------------------------------
# a. Check that the quote from the corpus associated with the current question
#    actually appears exactly once in the associated file
# ----------------------------------------------------------------------------
for question in questions:
    # This list will hold all the quotes from the corpus that contain the answer
    # to the current question, along with their start and end indices (see [***]
    # below). We call this a "gold span".
    question["spans"] = []

    # NOTE: For unanswerable questions, the question["gold"] field is empty and
    #       so the question["spans"] field is never filled
    for gold in question["gold"]:
        file  = gold["file"]
        quote = gold["quote"]

        with open(file, "r", encoding = "utf-8") as f:
            text = f.read()

        n = text.count(quote)
        if n != 1:
            raise RuntimeError(f"Quote \"{quote}\" found {n} times in file '{file}'")

        start = text.find(quote)

        # Record the gold span (see [***] above)
        question["spans"].append({
            "file":  file,
            "start": start,
            "end":   start + len(quote)
        })


# ----------------------------------------------
# b. Produce chunk retrieval performance metrics
# ----------------------------------------------
results = []

for question in questions:
    # Get the `nchunks_eval` corpus (chunk, score) pairs that better fit the
    # question
    top_chunks_eval = retrieve_chunks(question, model, embeddings, all_chunks, nchunks_eval)
    top_score       = top_chunks_eval[0][1]

    # Skip question if unanswerable
    if not question["spans"]:
        results.append({
            "id":         question["id"],
            "type":       question["type"],
            "answerable": False,
            "rank":       None,
            "top_score":  top_score
        })
        continue

    # Find the first chunk among those that better fit the question that
    # contains a gold span
    # -> rank=1 means "very good"
    rank = None
    for r, (chunk, score) in enumerate(top_chunks_eval, start = 1):
        if any(check_overlap(chunk, span) for span in question["spans"]):
            rank = r
            break

    # See how many gold spans are there within the `top_k` top-scoring chunks
    # NOTE: `score` not used here
    ngold = sum(any(check_overlap(chunk, span) for chunk, score in top_chunks_eval[:top_k]) for span in question["spans"])

    results.append({
        "id":         question["id"],
        "type":       question["type"],
        "answerable": True,
        "rank":       rank,
        "top_score":  top_score,
        # Does the top-scoring chunk contain a gold span?
        "hit@1": (rank == 1),
        # Do the `top_k` top-scoring chunks contain a gold span?
        f"hit@{top_k}": (rank is not None and rank <= top_k),
        # 1/rank close to 1 means a gold span is contained in one of the
        # top-scoring chunks
        "rank_inv": 1.0/rank if rank else 0.0,
        # Fraction of gold spans found within the `top_k` top-scoring chunks
        f"recall@{top_k}": ngold/len(question["spans"])
    })


# ------------------------------
# c. Print the evaluation report
# ------------------------------
header = f"\n{"id":6} {"type":13} {"rank":>5} {f"recall@{top_k}":>11} {"top score":>12}"
print(header)
print("-" * len(header))

for result in results:
    recall = f"{result[f"recall@{top_k}"]:.2f}" if result["answerable"] else "-"
    print(f"{result["id"]:6} {result["type"]:13} {str(result["rank"]):>5} {recall:>11} {result["top_score"]:12.3f}")

answerable = [result for result in results if result["answerable"]]
print(f"\nAnswerable questions: {len(answerable)}\n")

print(f"hit@1\t\t= {             100.0*np.mean([result["hit@1"]           for result in answerable]):.2f}%")
print(f"hit@{top_k}\t\t= {       100.0*np.mean([result[f"hit@{top_k}"]    for result in answerable]):.2f}%")
print(f"MRR@{nchunks_eval}\t\t= {100.0*np.mean([result["rank_inv"]        for result in answerable]):.2f}%")
print(f"avg recall@{top_k}\t= {  100.0*np.mean([result[f"recall@{top_k}"] for result in answerable]):.2f}%")

with open(evaluations_file, "w", encoding = "utf-8") as f:
    json.dump(results, f, indent = 2)

print(f"\nRAG evaluation report dumped to file '{evaluations_file}'\n")


# =============================================================================
# 4. Have the vLLM server generate responses to user-defined questions with and
#    without RAG
# =============================================================================
answers = []

for question in questions:
    top_k_chunks_gen = retrieve_chunks(question, model, embeddings, all_chunks, top_k)

    answer_rag   = generate(question["question"], top_k_chunks_gen)
    answer_norag = generate(question["question"], [])

    answers.append({
        "id":       question["id"],
        "type":     question["type"],
        "question": question["question"],
        "top chunks": [{
            "file":  chunk["filename"],
            "start": chunk["start"],
            "end":   chunk["end"],
            "score": score
        } for chunk, score in top_k_chunks_gen],
        "answer_rag":   answer_rag,
        "answer_norag": answer_norag,
    })

    print("=" * 80)
    print(f"Question {question["id"]} ({question["type"]}): {question["question"]}")
    print(f"\n[RAG]\n{answer_rag}")
    print(f"\n[NO RAG]\n{answer_norag}")

with open(answers_file, "w", encoding = "utf-8") as f:
    json.dump(answers, f, indent = 2)

print(f"\nAnswers dumped to file '{answers_file}'")

##while True:
##    question = input("\nQuestion (empty to quit): ").strip()
##    if not question: break
##
##    top_k_chunks_gen = retrieve_chunks(question, model, embeddings, all_chunks, top_k)
##
##    print("\n***** Answer with retrieval *****")
##    print(f"{top_k} best scoring chunks")
##
##    for rank, (chunk, score) in enumerate(top_k_chunks_gen, start = 1):
##        print(f"{rank}. {chunk['filename']} [{chunk['start']}:{chunk['end']}]\tScore: {score:.3f}")
##
##    print(generate(question, top_k_chunks_gen))
##
##    print("\n***** Answer without retrieval (closed-book) *****")
##    print(generate(question, []))
