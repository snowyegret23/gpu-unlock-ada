import random
from dataclasses import dataclass


WINDOWS = (131072, 262144)
ANSWER_TOKENS = 32
SPECIAL_TOKEN_MARGIN = 8
FIT_TOLERANCE = 96
DEPTHS = (10, 50, 90)
INSTRUCTIONS = (
    "The following dispatch ledger is in chronological order. "
    "Use only this ledger to answer the question after the records. "
    "Reply with the identifier alone. If the ledger does not contain the answer, reply UNKNOWN.\n"
    "Records:"
)


@dataclass(frozen=True)
class Question:
    task: str
    text: str
    answer: str

    @property
    def suffix(self):
        return f"\nEnd of records.\nQuestion: {self.text}\nAnswer:"


def seal_record(parcel, seal):
    return f"Parcel {parcel} bears seal {seal}."


def assignment(courier, parcel):
    return f"Courier {courier} was assigned parcel {parcel}."


def check_in(courier, station):
    return f"Courier {courier} checked in at station {station}."


def seal_question(parcel):
    return f"Which seal is recorded for parcel {parcel}?"


class Ledger:
    def __init__(self, seed):
        self.random = random.Random(seed)
        self.issued = set()
        self.filler = []
        self.anchors = {}
        self.questions = []
        for depth in DEPTHS:
            parcel, seal = self.code("P"), self.code("S")
            self.anchors[depth] = [seal_record(parcel, seal)]
            self.questions.append(Question(f"recall_{depth}", seal_question(parcel), seal))

        courier, parcel, seal = self.code("C"), self.code("P"), self.code("S")
        self.anchors[10].append(assignment(courier, parcel))
        self.anchors[90].append(seal_record(parcel, seal))
        self.questions.append(Question("two_hop", f"Which seal is on the parcel assigned to courier {courier}?", seal))

        traveler = self.code("C")
        for depth in DEPTHS:
            station = self.code("T")
            self.anchors[depth].append(check_in(traveler, station))
        self.questions.append(Question("latest_state", f"At which station did courier {traveler} last check in?", station))
        self.questions.append(Question("unanswerable", seal_question(self.code("P")), "UNKNOWN"))

    def code(self, prefix):
        while True:
            value = f"{prefix}{self.random.randrange(1_000_000):06d}"
            if value not in self.issued:
                self.issued.add(value)
                return value

    def document(self, count):
        while len(self.filler) < count:
            batch = []
            for _ in range(32):
                courier, parcel = self.code("C"), self.code("P")
                batch.extend((assignment(courier, parcel), seal_record(parcel, self.code("S")),
                              check_in(courier, self.code("T")), check_in(courier, self.code("T"))))
            self.random.shuffle(batch)
            self.filler.extend(batch)
        lines = [INSTRUCTIONS]
        start = 0
        for depth in DEPTHS:
            end = count * depth // 100
            lines.extend(self.filler[start:end])
            lines.extend(self.anchors[depth])
            start = end
        lines.extend(self.filler[start:count])
        return "\n".join(lines)

    def fit(self, context, count_tokens):
        budget = context - ANSWER_TOKENS - SPECIAL_TOKEN_MARGIN
        longest = max((q.suffix for q in self.questions), key=count_tokens)
        base = count_tokens(self.document(0) + longest)
        sample_cost = count_tokens(self.document(128) + longest) - base
        if sample_cost <= 0 or base > budget:
            raise ValueError("Tokenizer could not size the dispatch ledger.")
        low = 0
        high = min(context, 2 * (budget - base) * 128 // sample_cost + 128)
        while low <= high:
            mid = (low + high) // 2
            document = self.document(mid)
            size = count_tokens(document + longest)
            if budget - FIT_TOLERANCE // 2 <= size <= budget:
                return document
            if size > budget:
                high = mid - 1
            else:
                low = mid + 1
        raise ValueError(f"Could not fit a tokenized ledger to the {context}-token window.")
