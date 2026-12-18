"""판 간 일치 검사가 한 판 안의 엇갈린 건수를 잡는지 본다.
문장은 검사용으로 만든 예시이며 실제 원고 문장이 아니다."""
from papercheck.checks import topic_values
from papercheck.extract import Sentence

TOPIC = {"id": "offtake", "max_distance": 30, "en_max_distance": 60,
         "ko": [r"수요처\s*(?:철회|확보의\s*어려움|불확실)"],
         "en": [r"(?:offtake|offtaker|buyer|demand)s?\b[^.]{0,30}?(?:withdr|uncertain|difficult|lack)",
                r"(?:withdr|uncertain|difficult|lack)\w*\s+(?:of\s+)?(?:an?\s+)?(?:offtake|offtaker|buyer)"]}


def test_detects_four_vs_two():
    sents = [
        Sentence("ko", "p.1", "수요처 철회·불확실 4건, 인허가 2건이다."),
        Sentence("en", "p.1", "Offtaker withdrawal or uncertainty accounted for 4 cases."),
        Sentence("en", "p.2", "Only two projects cited a lack of offtake as the reason."),
    ]
    rows = topic_values(sents, [TOPIC])
    vals = sorted(r.data for r in rows)
    assert vals == ["2", "4", "4"]
    assert all(r.verdict == "불일치" for r in rows)


def test_consistent_is_ok():
    sents = [Sentence("ko", "p.1", "수요처 철회·불확실 4건이다."),
             Sentence("en", "p.1", "Four projects cited offtake uncertainty.")]
    rows = topic_values(sents, [TOPIC])
    assert [r.verdict for r in rows] == ["일치", "일치"]
