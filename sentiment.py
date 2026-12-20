"""Small, auditable finance-specific sentiment classifier for English headlines."""

import re

POSITIVE = set(
    """expand expands expanding expansion upgrades upgrade upgraded grew growth
    improves improvement improved positive record wins win won profit profits profitable
    gains gained gain jumps jump jumped surges surge surged rises rise rose rising up boost
    boosts strong stronger rallies rally rallied rebound beats beat beats outperform
    recovery recovers adds added adds buyback hikes climbs bullish high tops turnaround
    secured secures bags bagged receives award awarded awards approves approval approved
    clearance partnership partners partners revival launches launches launched signs
    accelerates milestone dividend dividends higher upside acquisition orders increase
    increased increases robust growth""".split()
)
NEGATIVE = set(
    """declines fell declined falls fall falling down drops drop dropped loss losses
    cuts cut weak weaker weakness negative slumps slump slumped downgrade downgrades
    downgraded default debt penalty penalties fined fine investigation probe lawsuit
    miss misses missed bearish underperform selloff slips slipped plunge plunges plunged
    crash crashes volatile volatility risks risk pressure warn warns warning low lows
    lower downside slowdown delays delay halts suspended suspension fraud cancels
    cancellation concern concerns reduced decreases shrinks exits layoffs dispute
    rejection rejects resigns resignation breach demand-notice""".split()
)
NEGATORS = {
    "no",
    "without",
    "not",
    "never",
    "denies",
    "denied",
    "fails",
    "failed",
    "avoid",
    "avoids",
}


def classify(title):
    text = title.lower()
    # In a phrase about expenses, the direction of the move has the opposite meaning.
    text = re.sub(
        r"\b(?:loss(?:es)?|costs?|debt) (?:narrow\w*|fall\w*|fell|drop\w*|declin\w*|decreas\w*)",
        "improved",
        text,
    )
    text = re.sub(
        r"\b(?:loss(?:es)?|costs?|debt) (?:widen\w*|grow\w*|grew|ris\w*|rose|increas\w*)",
        "weakness",
        text,
    )
    text = re.sub(
        r"\bprofits? (?:drop\w*|fall\w*|fell|declin\w*|down|slip\w*|plung\w*)",
        "weakness",
        text,
    )
    text = re.sub(r"\b(?:net |quarterly )?profit\b", "earnings", text)
    tokens = re.findall(r"[a-z]+", text)
    score = 0
    for i, word in enumerate(tokens):
        sign = int(word in POSITIVE) - int(word in NEGATIVE)
        if NEGATORS.intersection(tokens[max(0, i - 3) : i]):
            sign *= -1
        score += sign
    return (score > 0) - (score < 0)


def event(title):
    for category, terms in [
        ("Earnings", r"profit|quarter|results|earnings|q[1-4]\b|revenue"),
        ("Capital", r"buyback|dividend|split|bonus shares|fundrais|qip|issue of"),
        (
            "Regulation",
            r"sebi|litigation|penalty|tax demand|fine |court|approval|regulator",
        ),
        (
            "Deal",
            r"acquisition|acquire|stake|merger|contract|order worth|partnership|venture",
        ),
        ("Leadership", r"appoint|resign|ceo|director"),
        ("Operations", r"capacity|expan|launch|facility|plant|production"),
    ]:
        if re.search(terms, title, re.I):
            return category
    return "Other"


def finbert(texts, folder, threads=1):
    """Quantized ProsusAI FinBERT via Xenova ONNX. Label order comes from the model."""
    import json

    import numpy as np
    import onnxruntime as ort
    from tokenizers import Tokenizer

    ort.disable_telemetry_events()
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = threads
    session = ort.InferenceSession(
        str(folder / "model_quantized.onnx"), opts, providers=["CPUExecutionProvider"]
    )
    tokenizer = Tokenizer.from_file(str(folder / "tokenizer.json"))
    tokenizer.enable_padding()
    tokenizer.enable_truncation(max_length=128)
    labels = json.loads((folder / "config.json").read_text())["id2label"]
    output = []
    for i in range(0, len(texts), 8):
        batch = tokenizer.encode_batch(texts[i : i + 8])
        inputs = {
            key: np.array([getattr(t, attr) for t in batch], dtype=np.int64)
            for key, attr in [
                ("input_ids", "ids"),
                ("attention_mask", "attention_mask"),
                ("token_type_ids", "type_ids"),
            ]
        }
        logits = session.run(None, inputs)[0]
        for scores in logits:
            p = np.exp(scores - scores.max())
            p /= p.sum()
            label = labels[str(p.argmax())].lower()
            output.append(
                (
                    {"positive": 1, "negative": -1, "neutral": 0}[label],
                    round(float(p.max()), 4),
                )
            )
    return output
