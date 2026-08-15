
import re
import unicodedata
from dataclasses import dataclass
from typing import Dict, List, Tuple, Optional

import streamlit as st

# =========================================================
# 기본 설정
# =========================================================
st.set_page_config(page_title="서·논술형 자동 채점기", layout="wide")

METHODS = ["정의", "예시", "인과", "분석", "비교와 대조", "분류와 구분"]

# 최신 협의 원칙:
# - 정확한 용어가 없어도 '의미'가 구현되면 설명 방법 자체는 인정 가능
# - 다만 원문 문항의 '괄호 안 방법명 표기'까지 엄격히 볼지 선택 가능
DEFAULT_REQUIRE_METHOD_LABEL = False

# =========================================================
# 텍스트 유틸
# =========================================================
def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text or "")
    text = text.lower().strip()
    text = re.sub(r"\s+", " ", text)
    return text

def contains_any(text: str, patterns: List[str]) -> bool:
    t = normalize(text)
    return any(re.search(p, t) for p in patterns)

def contains_all_groups(text: str, groups: List[List[str]]) -> bool:
    """각 그룹에서 최소 1개 패턴씩 발견되어야 True."""
    return all(contains_any(text, group) for group in groups)

def has_contradiction(text: str, contradiction_patterns: List[str]) -> bool:
    return contains_any(text, contradiction_patterns)

def extract_method_label(text: str) -> Optional[str]:
    t = normalize(text)
    aliases = {
        "정의": ["정의"],
        "예시": ["예시", "예"],
        "인과": ["인과", "원인과 결과", "원인·결과", "원인 결과"],
        "분석": ["분석"],
        "비교와 대조": ["비교와 대조", "비교·대조", "비교대조", "대조"],
        "분류와 구분": ["분류와 구분", "분류·구분", "분류구분", "분류", "구분"],
    }
    parens = re.findall(r"[\(\（]([^()（）]+)[\)\）]", t)
    candidate = parens[-1] if parens else ""
    for canonical, names in aliases.items():
        if any(name in candidate for name in names):
            return canonical
    return None

# =========================================================
# 설명 방법 판별
# '키워드'는 단서이고, 최종적으로 의미 관계를 함께 확인한다.
# =========================================================
METHOD_CUES = {
    "정의": [
        r".+(?:이란|란|은|는).*(?:말한다|뜻한다|의미한다|전기 현상|개념)",
        r".+(?:라고 한다|이라 한다)",
    ],
    "예시": [
        r"(?:예를 들어|예로|대표적으로|구체적으로)",
        r"(?:커피숍|도서관|공부 모임|에드몽 드 벨라미|크리스티|올림픽|피겨 스케이팅)",
    ],
    "인과": [
        r"(?:때문에|까닭에|므로|로 인해|에 따라|해서|하여).*",
        r"(?:따라서|그러므로|그 결과)",
    ],
    "분석": [
        r"(?:요소|부분|구성|이루어져|담겨).*",
    ],
    "비교와 대조": [
        r"(?:반면|와 달리|과 달리|차이|공통점|둘 다|같지만|그러나|하지만)",
    ],
    "분류와 구분": [
        r"(?:에 따라|기준으로).*(?:나뉘|구분|분류|묶)",
        r"(?:종류|범주).*(?:나뉘|구분|분류)",
    ],
}

def method_feature_present(method: str, sentence: str) -> bool:
    t = normalize(sentence)

    if method == "정의":
        # 단순 특징 진술이 아니라 대상의 뜻/개념을 규정해야 함
        target = contains_any(t, [r"정전기", r"사회적 촉진", r"사회적 억제", r"인공 지능", r"예술"])
        definitional = contains_any(t, METHOD_CUES["정의"])
        return target and definitional

    if method == "예시":
        # 구체 사례가 실제로 있어야 함
        explicit = contains_any(t, [r"예를 들어", r"예로", r"대표적으로", r"구체적으로"])
        concrete = contains_any(
            t,
            [r"커피숍", r"도서관", r"공부 모임", r"에드몽 드 벨라미",
             r"크리스티", r"올림픽", r"피겨 스케이팅", r"14.?20세기", r"1만 5,?000"]
        )
        return explicit and concrete

    if method == "인과":
        causal_marker = contains_any(t, METHOD_CUES["인과"])
        # 최소한 서로 다른 명제 2개가 연결되어야 하므로 접속표지 전후에 내용이 있는지 간단 검사
        split_ok = bool(re.search(r".+(?:때문에|므로|로 인해|해서|하여).+|.+(?:따라서|그러므로|그 결과).+", t))
        return causal_marker and split_ok

    if method == "분석":
        # 전체-부분/요소 관계가 필요
        element_word = contains_any(t, [r"감정", r"철학", r"경험", r"관점", r"환경", r"요소", r"부분"])
        structure_word = contains_any(t, [r"구성", r"이루어", r"담겨", r"요소"])
        return element_word and structure_word

    if method == "비교와 대조":
        # 둘 이상의 대상 + 차이/공통 관계
        pair = (
            contains_any(t, [r"쉬운 과제"]) and contains_any(t, [r"어려운 과제", r"도전"])
        ) or (
            contains_any(t, [r"실생활 전기"]) and contains_any(t, [r"정전기"])
        ) or (
            contains_any(t, [r"인간", r"인간의 작품", r"인간 예술"]) and
            contains_any(t, [r"인공 지능", r"ai"])
        )
        contrast = contains_any(t, METHOD_CUES["비교와 대조"])
        return pair and contrast

    if method == "분류와 구분":
        criterion = contains_any(t, [r"에 따라", r"기준으로"])
        category = contains_any(t, [r"나뉘", r"구분", r"분류", r"묶"])
        return criterion and category

    return False

def infer_methods(sentence: str) -> List[str]:
    return [m for m in METHODS if method_feature_present(m, sentence)]

# =========================================================
# 제재별 정답 데이터
# =========================================================
SET_DATA = {
    1: {
        "title": "1세트: 사회적 촉진·사회적 억제와 학습 전략",
        "q1": {
            "㉠": {
                "required_groups": [[r"쉬운", r"어렵지 않", r"큰 노력.*필요하지 않", r"큰 노력.*필요 없"]],
                "contradictions": [r"어려운 과제", r"도전.*과제"],
                "model": "비교적 쉬운 취미 생활이나 큰 노력을 들일 필요가 없는 과제",
                "synonyms": "쉬운 과제, 비교적 쉬운 과제, 큰 노력이 필요하지 않은 과제",
            },
            "㉡": {
                "required_groups": [[r"혼자"], [r"집중", r"공부", r"연습"]],
                "contradictions": [r"함께", r"모임", r"여럿", r"다른 사람.*같이"],
                "model": "충분히 연습하며 익숙해질 때까지 차분하게 혼자 집중함",
                "synonyms": "혼자 집중함, 차분하게 혼자 공부함, 익숙해질 때까지 혼자 연습함",
            },
            "㉢": {
                "required_groups": [[r"사회적 억제"]],
                "contradictions": [r"사회적 촉진"],
                "model": "사회적 억제",
                "synonyms": "사회적 억제 현상",
            },
        },
        "source_groups": [
            [r"쉬운", r"취미", r"노력", r"친숙", r"좋아하는 과목", r"커피숍", r"도서관", r"공부 모임", r"다른 사람", r"함께", r"사회적 촉진"],
            [r"어려운", r"복잡", r"도전", r"연습", r"익숙", r"차분", r"혼자", r"집중", r"사회적 억제"],
        ],
        "contradictions": [
            r"어려운 과제.*함께.*효율", r"도전.*과제.*함께.*효율",
            r"쉬운 과제.*혼자.*(더|가장).*효율",
        ],
        "conclusion_patterns": [
            r"쉬운.*(?:함께|커피숍|도서관|모임)",
            r"어려운.*(?:혼자|집중|연습|익숙)",
        ],
        "stable_methods": ["예시", "비교와 대조"],
        "model_by_method": {
            "예시": "예를 들어 비교적 쉬운 과제를 할 때는 커피숍이나 도서관에서 하거나 공부 모임을 만들어 다른 사람들과 함께 공부할 수 있다. (예시)",
            "비교와 대조": "쉬운 과제는 다른 사람들과 함께하는 것이 효율적인 반면, 지나치게 어렵거나 도전적인 과제는 익숙해질 때까지 혼자 집중하는 것이 좋다. (비교와 대조)",
            "정의": "이 지문만으로는 안정적인 정의 문장을 구성하기 어렵습니다.",
            "인과": "지문은 활용 전략을 제시하지만 명시적 원인-결과 설명은 약하므로 대표 모범답안으로 권장하지 않습니다.",
            "분석": "전체-부분 구조가 제시되지 않아 권장하지 않습니다.",
            "분류와 구분": "난이도에 따른 두 범주를 추론할 수는 있으나 지문에서 분류 기준을 직접 설명하지 않아 대표 모범답안으로 권장하지 않습니다.",
        },
        "q3": {
            "visual_required": [[r"혼자"], [r"집중", r"공부", r"문제", r"책상"]],
            "audio_required_any": [r"조용", r"고요", r"소리.*줄", r"소음.*없", r"무음", r"작은 소리", r"잔잔"],
            "effect_grounding": [r"어려운", r"도전", r"혼자", r"집중", r"차분", r"익숙", r"연습"],
            "contradictions": [r"친구.*함께", r"여럿.*함께", r"시끄", r"경쾌.*군중"],
            "visual_model": "조용한 공간에서 한 학생이 혼자 책상에 앉아 어려운 문제에 집중하는 모습을 보여준다.",
            "visual_effect_model": "주변에 다른 사람 없이 혼자 집중하는 모습을 보여 줌으로써 어려운 과제는 익숙해질 때까지 차분하게 혼자 집중하는 것이 좋다는 점을 전달한다.",
            "audio_model": "주변의 말소리와 배경음악을 최소화하고 연필 쓰는 소리나 책장 넘기는 작은 소리만 들려준다.",
            "audio_effect_model": "주변 소음을 줄여 차분한 분위기를 조성함으로써 어려운 과제에서는 혼자 집중하는 것이 좋다는 점을 강조한다.",
        },
    },
    2: {
        "title": "2세트: 정전기의 특징",
        "q1": {
            "㉠": {
                "required_groups": [[r"고여", r"고인", r"머물", r"흐르지 않"]],
                "contradictions": [r"흐르는 물", r"폭포", r"떨어지는 물"],
                "model": "높은 곳에 고여 있는 물",
                "synonyms": "고여 있는 물, 높은 곳에 고인 물, 흐르지 않고 머물러 있는 물",
            },
            "㉡": {
                "required_groups": [[r"전하"], [r"이동하지 않", r"머물", r"정지", r"흐르지 않"]],
                "contradictions": [r"전하.*이동함", r"전하.*흐름"],
                "model": "전하가 이동하지 않고 머물러 있음",
                "synonyms": "전하가 이동하지 않음, 전하가 머물러 있음, 전하가 정지해 있음",
            },
            "㉢": {
                "required_groups": [[r"위험하지 않", r"위험.*없", r"피해.*없"]],
                "contradictions": [r"위험하다", r"감전.*위험"],
                "model": "위험하지 않음",
                "synonyms": "위험성이 없음, 별 피해가 없음",
            },
        },
        "source_groups": [
            [r"정전기", r"전하", r"정지", r"이동하지 않", r"머물", r"고여", r"고인", r"높은 곳", r"전압", r"위험하지 않", r"피해.*없"],
            [r"실생활 전기", r"흐르는 물", r"전하.*이동", r"감전", r"위험"],
        ],
        "contradictions": [
            r"정전기.*전하.*이동(?!하지)", r"정전기.*흐르는 물",
            r"정전기.*(?:전압.*높).*(?:그래서|때문에).*위험",
        ],
        "conclusion_patterns": [
            r"정전기.*(?:이동하지 않|머물|정지)",
            r"정전기.*위험하지 않",
        ],
        "stable_methods": ["정의", "인과", "비교와 대조"],
        "model_by_method": {
            "정의": "정전기는 전하가 이동하지 않고 머물러 있는 전기 현상을 말한다. (정의)",
            "인과": "정전기는 전압이 매우 높지만 전하가 이동하지 않고 머물러 있기 때문에 위험하지 않다. (인과)",
            "비교와 대조": "실생활 전기는 전하가 이동하는 반면, 정전기는 전하가 이동하지 않고 머물러 있다. (비교와 대조)",
            "예시": "지문의 '흐르는 물/고여 있는 물'은 비유이므로 예시 방법으로 자동 인정하지 않습니다.",
            "분석": "전체-부분 구조가 제시되지 않아 권장하지 않습니다.",
            "분류와 구분": "분류 기준과 범주가 제시되지 않아 권장하지 않습니다.",
        },
        "q3": {
            "visual_required": [[r"물"], [r"고여", r"고인", r"머물", r"흐르지 않", r"떨어지지 않"]],
            "audio_required_any": [r"고요", r"조용", r"무음", r"소리.*없", r"흐르는 소리.*없", r"정적"],
            "effect_grounding": [r"전하", r"이동하지 않", r"머물", r"정지", r"위험하지 않", r"고여", r"고인"],
            "contradictions": [r"폭포", r"거세게 흐", r"물이.*흐른", r"전하.*이동함", r"위험하다"],
            "visual_model": "높은 곳에 많은 양의 물이 고여 있지만 아래로 흐르거나 떨어지지 않고 그대로 머물러 있는 모습을 보여준다.",
            "visual_effect_model": "높은 곳의 물이 움직이지 않는 모습을 보여 줌으로써 정전기는 전하가 이동하지 않고 머물러 있어 위험하지 않다는 특성을 드러낸다.",
            "audio_model": "장면 1의 거센 물소리를 없애고 물이 흐르지 않는 고요한 분위기를 조성한다.",
            "audio_effect_model": "흐르는 물소리를 없앰으로써 전하가 이동하지 않고 머물러 있는 정전기의 특성을 강조한다.",
        },
    },
    3: {
        "title": "3세트: 인공 지능이 그린 그림과 인간 예술",
        "q1": {
            "㉠": {
                "required_groups": [[r"로봇"], [r"피겨", r"스케이팅"], [r"완벽", r"실수.*없"]],
                "contradictions": [r"인간 선수"],
                "model": "한 번의 실수 없이 완벽하게 피겨 스케이팅을 하는 로봇",
                "synonyms": "완벽하게 피겨 스케이팅하는 로봇, 실수 없이 경기하는 로봇",
            },
            "㉡": {
                "required_groups": [
                    [r"감정.*없", r"감정.*느끼지 못", r"철학.*없", r"이야기.*없"],
                    [r"예술.*보기 어렵", r"예술.*아니", r"예술.*보기 힘"],
                ],
                "contradictions": [r"감정.*있", r"독자.*철학.*있", r"예술.*가치.*전혀 없"],
                "model": "감정을 느끼지 못하고 독자적인 철학이나 이야기가 없기 때문에 예술로 보기 어렵다.",
                "synonyms": "감정이 없어서 예술로 보기 어렵다 / 고유한 철학·이야기가 없어 예술로 보기 어렵다",
            },
            "㉢": {
                "required_groups": [[r"미술계.*변화", r"예술.*범주.*확장", r"예술.*범위.*넓", r"상징.*가치"]],
                "contradictions": [r"가치.*전혀 없", r"아무 가치.*없"],
                "model": "기존 미술계에 큰 변화를 가져오고 예술의 범주를 확장할 수 있다는 점에서 상징적 가치를 지닌다.",
                "synonyms": "미술계에 변화를 가져옴 / 예술의 범위를 넓힐 수 있음 / 상징적인 가치가 있음",
            },
        },
        "source_groups": [
            [r"에드몽 드 벨라미", r"14.?20세기", r"1만 5,?000", r"알고리즘", r"데이터", r"크리스티", r"43만 2,?000"],
            [r"감정", r"철학", r"경험", r"관점", r"환경", r"이야기", r"인간", r"인공 지능", r"ai", r"예술", r"미술계", r"범주", r"확장", r"감동"],
        ],
        "contradictions": [
            r"인공 지능.*감정.*있", r"인공 지능.*독자.*철학.*있",
            r"인공 지능.*가치.*전혀 없",
            r"인간.*감정.*없",
        ],
        "conclusion_patterns": [
            r"인간.*(?:감정|철학|경험|관점|환경).*(?:예술|감동)",
            r"인공 지능.*(?:감정.*없|철학.*없|이야기.*없).*(?:예술.*보기 어렵|예술.*아니)",
            r"인공 지능.*(?:미술계.*변화|예술.*범주.*확장|상징.*가치)",
        ],
        "stable_methods": ["예시", "인과", "분석", "비교와 대조"],
        "model_by_method": {
            "예시": "예를 들어 인공 지능이 그린 「에드몽 드 벨라미」는 14~20세기의 초상화 1만 5,000점을 토대로 알고리즘과 데이터를 사용해 만들어진 작품이다. (예시)",
            "인과": "인간의 작품에는 작가의 감정이나 철학, 삶의 경험과 관점 등이 담겨 있기 때문에 예술로 볼 수 있다. (인과)",
            "분석": "인간의 작품에는 작가의 감정과 철학, 삶의 경험, 세상을 바라보는 관점, 주변 환경 등의 요소가 종합적으로 담겨 있다. (분석)",
            "비교와 대조": "인간의 작품에는 작가의 감정과 철학 등이 담겨 있는 반면, 인공 지능은 감정을 느끼지 못하고 독자적인 철학이나 이야기가 없다. (비교와 대조)",
            "정의": "지문은 인간 예술과 AI 예술의 특성을 논의하지만 개념 자체를 정의하지 않아 대표 모범답안으로 권장하지 않습니다.",
            "분류와 구분": "분류 기준과 범주가 제시되지 않아 권장하지 않습니다.",
        },
        "q3": {
            "visual_required": [[r"화가", r"작가", r"인간"], [r"감정", r"경험", r"철학", r"관점", r"감동", r"그림", r"작품"]],
            "audio_required_any": [r"감정", r"경험", r"목소리", r"내레이션", r"감동", r"음악", r"따뜻", r"울림"],
            "effect_grounding": [r"감정", r"철학", r"경험", r"관점", r"환경", r"감동", r"울림"],
            "contradictions": [r"인간.*감정.*없", r"인간.*철학.*없", r"기계음.*인간.*감정"],
            "visual_model": "화가가 자신의 경험과 감정을 담아 그림을 그리고, 완성된 작품을 바라보는 관람객이 감동하는 모습을 보여준다.",
            "visual_effect_model": "작가가 자신의 감정과 경험을 작품에 담는 모습을 보여 줌으로써 인간의 작품에는 작가의 감정과 삶의 경험 등이 담겨 있어 감상자에게 남다른 감동을 준다는 점을 드러낸다.",
            "audio_model": "작가가 자신의 경험과 감정을 이야기하는 목소리를 배경에 들려준다.",
            "audio_effect_model": "작가의 감정과 경험이 담긴 목소리를 들려줌으로써 인간의 작품에는 작가의 고유한 감정과 삶이 담겨 있어 감상자에게 울림을 줄 수 있다는 점을 강조한다.",
        },
    },
}

# =========================================================
# Q1 채점
# =========================================================
def grade_q1(set_no: int, answers: Dict[str, str]) -> Dict:
    data = SET_DATA[set_no]["q1"]
    results = {}
    correct_count = 0

    for blank, rule in data.items():
        answer = answers.get(blank, "")
        req_ok = contains_all_groups(answer, rule["required_groups"])
        contradiction = has_contradiction(answer, rule["contradictions"])
        passed = bool(answer.strip()) and req_ok and not contradiction

        results[blank] = {
            "pass": passed,
            "required_ok": req_ok,
            "contradiction": contradiction,
            "model": rule["model"],
            "synonyms": rule["synonyms"],
        }
        correct_count += int(passed)

    return {"results": results, "correct_count": correct_count, "total": len(data)}

# =========================================================
# Q2 채점
# =========================================================
def source_grounded(set_no: int, sentence: str) -> bool:
    """
    '본문에 제시된 내용만 활용' 판정.
    자동 채점의 한계상 완전한 의미 검증은 불가능하므로:
    1) 본문 핵심 의미망 중 하나 이상과 연결
    2) 사전에 정의한 오개념/반대 방향 패턴이 없어야 함
    """
    data = SET_DATA[set_no]
    t = normalize(sentence)
    any_source = any(contains_any(t, group) for group in data["source_groups"])
    contradiction = has_contradiction(t, data["contradictions"])
    return any_source and not contradiction

def conclusion_direction_ok(set_no: int, sentence: str) -> bool:
    """문항에서 요구한 결론 방향이 문장에 나타나는지 확인."""
    return contains_any(sentence, SET_DATA[set_no]["conclusion_patterns"])

def grade_q2_sentence(
    set_no: int,
    sentence: str,
    selected_method: Optional[str],
    require_label: bool
) -> Dict:
    inferred = infer_methods(sentence)
    label = extract_method_label(sentence)

    # 사용자가 UI에서 방법을 선택했으면 그 방법이 실제 문장에 구현되어야 한다.
    # 선택하지 않았다면 괄호 표기 -> 실제 구현 순으로 판단한다.
    target_method = selected_method or label
    feature_ok = bool(target_method and method_feature_present(target_method, sentence))

    # 최신 협의사항: 용어 없이도 의미가 구현되면 인정.
    # 원문 형식 조건을 엄격 적용하는 옵션일 때만 괄호 표기를 필수로 한다.
    if require_label:
        label_ok = (label == target_method) and label is not None
    else:
        label_ok = True if feature_ok else False

    grounding_ok = source_grounded(set_no, sentence)
    conclusion_ok = conclusion_direction_ok(set_no, sentence)

    # 선택한 방법이 있을 때 그 방법의 특성이 드러나야 함
    passed = bool(sentence.strip()) and feature_ok and label_ok and grounding_ok and conclusion_ok

    return {
        "pass": passed,
        "target_method": target_method,
        "label": label,
        "inferred_methods": inferred,
        "feature_ok": feature_ok,
        "label_ok": label_ok,
        "grounding_ok": grounding_ok,
        "conclusion_ok": conclusion_ok,
    }

def grade_q2(
    set_no: int,
    s1: str,
    m1: Optional[str],
    s2: str,
    m2: Optional[str],
    require_label: bool
) -> Dict:
    r1 = grade_q2_sentence(set_no, s1, m1, require_label)
    r2 = grade_q2_sentence(set_no, s2, m2, require_label)

    method1 = r1["target_method"]
    method2 = r2["target_method"]

    different_methods = bool(method1 and method2 and method1 != method2)

    # 2·3세트 원문에는 '논리적 흐름' 조건이 명시됨.
    # 자동 판정에서는 두 문장이 동일 제재의 핵심 의미망에 연결되고,
    # 서로 모순되지 않으면 최소 연결성 인정.
    if set_no in (2, 3):
        coherence_ok = (
            source_grounded(set_no, s1)
            and source_grounded(set_no, s2)
            and not has_contradiction(s1 + " " + s2, SET_DATA[set_no]["contradictions"])
        )
    else:
        coherence_ok = True

    overall = r1["pass"] and r2["pass"] and different_methods and coherence_ok

    return {
        "overall": overall,
        "sentence1": r1,
        "sentence2": r2,
        "different_methods": different_methods,
        "coherence_ok": coherence_ok,
    }

# =========================================================
# Q3 채점
# =========================================================
def content_overlap(a: str, b: str) -> bool:
    """
    효과가 앞선 요소와 실제로 연결되는지 보는 간단한 의미 연결 검사.
    연출 핵심어의 교집합 + 지시 표현을 활용한다.
    """
    a = normalize(a)
    b = normalize(b)
    stop = {
        "보여준다", "들려준다", "사용한다", "한다", "통해", "함으로써",
        "효과", "강조한다", "드러낸다", "전달한다", "표현한다", "모습"
    }
    tokens_a = set(re.findall(r"[가-힣A-Za-z0-9]+", a))
    tokens_b = set(re.findall(r"[가-힣A-Za-z0-9]+", b))
    meaningful = {x for x in (tokens_a & tokens_b) if len(x) >= 2 and x not in stop}
    deictic = contains_any(b, [r"이러한", r"이 모습", r"이 장면", r"이 소리", r"이를 통해", r"이 음악", r"이 연출"])
    return bool(meaningful) or deictic

def grade_effect(set_no: int, element_text: str, effect_text: str) -> Dict:
    q3 = SET_DATA[set_no]["q3"]
    linked = content_overlap(element_text, effect_text)
    grounded = contains_any(effect_text, q3["effect_grounding"])
    contradiction = has_contradiction(effect_text, q3["contradictions"])

    # 본문 근거가 없으면 0점이라는 협의사항 반영
    # 2점: 요소 연결 + 본문 근거 + 모순 없음
    # 1점: 본문 근거는 있으나 요소와 연결이 약함
    # 0점: 본문 근거 없음 또는 모순
    if contradiction or not grounded:
        score = 0
    elif linked:
        score = 2
    else:
        score = 1

    return {
        "score": score,
        "linked": linked,
        "grounded": grounded,
        "contradiction": contradiction,
    }

def grade_q3(set_no: int, visual: str, visual_effect: str, audio: str, audio_effect: str) -> Dict:
    q3 = SET_DATA[set_no]["q3"]

    visual_ok = (
        bool(visual.strip())
        and contains_all_groups(visual, q3["visual_required"])
        and not has_contradiction(visual, q3["contradictions"])
    )

    audio_ok = (
        bool(audio.strip())
        and contains_any(audio, q3["audio_required_any"])
        and not has_contradiction(audio, q3["contradictions"])
    )

    ve = grade_effect(set_no, visual, visual_effect)
    ae = grade_effect(set_no, audio, audio_effect)

    # 자료상 [총 6점]이 명시된 것은 3세트 3번.
    # 1·2세트는 진단 결과만 제시하고 공식 점수를 임의로 부여하지 않음.
    if set_no == 3:
        official_score = int(visual_ok) + ve["score"] + int(audio_ok) + ae["score"]
    else:
        official_score = None

    return {
        "visual_ok": visual_ok,
        "audio_ok": audio_ok,
        "visual_effect": ve,
        "audio_effect": ae,
        "official_score": official_score,
    }

# =========================================================
# UI helpers
# =========================================================
def yesno(v: bool) -> str:
    return "통과" if v else "미통과"

def show_q1_result(result: Dict):
    st.subheader("채점 결과")
    st.write(f"빈칸 기준 충족: **{result['correct_count']} / {result['total']}**")
    for blank, r in result["results"].items():
        with st.expander(f"{blank}: {yesno(r['pass'])}", expanded=True):
            st.write(f"- 필수 의미 충족: **{yesno(r['required_ok'])}**")
            st.write(f"- 반대 개념/오개념 검출: **{'있음' if r['contradiction'] else '없음'}**")
            st.write(f"- 모범 답안: {r['model']}")
            st.write(f"- 인정 유사 표현: {r['synonyms']}")

def show_q2_sentence_result(label: str, r: Dict):
    st.markdown(f"#### {label}")
    st.write(f"- 최종 판정: **{yesno(r['pass'])}**")
    st.write(f"- 판정 대상 설명 방법: **{r['target_method'] or '판별되지 않음'}**")
    st.write(f"- 실제 문장에 해당 방법의 특성이 드러남: **{yesno(r['feature_ok'])}**")
    st.write(f"- 본문 근거 사용: **{yesno(r['grounding_ok'])}**")
    st.write(f"- 요구 결론 방향 확인: **{yesno(r['conclusion_ok'])}**")
    if r["label"] is not None:
        st.write(f"- 괄호 속 방법명: **{r['label']}**")
    st.write(f"- 문장에서 탐지된 설명 방법 후보: {', '.join(r['inferred_methods']) or '없음'}")

def show_q3_result(set_no: int, result: Dict):
    st.subheader("채점 결과")
    st.write(f"- 시각 요소: **{yesno(result['visual_ok'])}**")
    st.write(
        f"- 시각 효과: **{result['visual_effect']['score']} / 2** "
        f"(앞 요소와 연결: {yesno(result['visual_effect']['linked'])}, "
        f"본문 근거: {yesno(result['visual_effect']['grounded'])})"
    )
    st.write(f"- 청각 요소: **{yesno(result['audio_ok'])}**")
    st.write(
        f"- 청각 효과: **{result['audio_effect']['score']} / 2** "
        f"(앞 요소와 연결: {yesno(result['audio_effect']['linked'])}, "
        f"본문 근거: {yesno(result['audio_effect']['grounded'])})"
    )
    if set_no == 3:
        st.success(f"총점: **{result['official_score']} / 6점**")
        st.caption("배점: 시각 요소 1점 + 시각 효과 2점 + 청각 요소 1점 + 청각 효과 2점")
    else:
        st.info("이 연습 자료에는 이 문항의 총점이 명시되어 있지 않아 공식 점수 대신 진단 결과만 표시합니다.")

def show_models(set_no: int):
    data = SET_DATA[set_no]
    st.markdown("### 모범 답안 / 허용 방법별 예시")
    st.caption("설명 방법은 정확한 용어보다 실제 문장에 그 의미 관계가 구현되었는지를 우선 판정합니다.")
    for method in METHODS:
        st.markdown(f"**{method}**: {data['model_by_method'][method]}")

    q3 = data["q3"]
    st.markdown("#### 영상 기획안 모범 답안")
    st.write(f"**시각 요소:** {q3['visual_model']}")
    st.write(f"**시각 효과:** {q3['visual_effect_model']}")
    st.write(f"**청각 요소:** {q3['audio_model']}")
    st.write(f"**청각 효과:** {q3['audio_effect_model']}")

# =========================================================
# APP
# =========================================================
st.title("2회 시험 대비 서·논술형 자동 채점기")
st.caption(
    "1~3세트 연습 문항용 규칙 기반 채점기입니다. "
    "키워드 단순 일치가 아니라 필수 의미, 설명 방법의 실제 구현, 오개념, 결론 방향을 함께 검사합니다."
)

with st.sidebar:
    set_no = st.selectbox(
        "세트 선택",
        options=[1, 2, 3],
        format_func=lambda x: SET_DATA[x]["title"],
    )
    question = st.radio("문항 선택", ["서·논술형 1", "서·논술형 2", "서·논술형 3"])
    require_label = st.checkbox(
        "2번에서 괄호 속 설명 방법 명칭까지 필수로 채점",
        value=DEFAULT_REQUIRE_METHOD_LABEL,
        help=(
            "해제하면 최신 협의 원칙에 따라 정확한 용어가 없어도 해당 설명 방법의 의미가 "
            "문장에 구현되면 방법 자체는 인정합니다. 체크하면 원문 형식 조건까지 엄격 적용합니다."
        ),
    )

st.header(SET_DATA[set_no]["title"])

if question == "서·논술형 1":
    st.markdown("### 표 빈칸 채우기")
    answers = {}
    for blank, rule in SET_DATA[set_no]["q1"].items():
        answers[blank] = st.text_input(f"{blank} 답안", key=f"q1-{set_no}-{blank}")

    if st.button("1번 채점", type="primary"):
        show_q1_result(grade_q1(set_no, answers))

elif question == "서·논술형 2":
    st.markdown("### 설명 방법 2가지 활용 문장 쓰기")
    st.info(
        "설명 방법은 정확한 명칭보다 실제 의미 구조를 우선 판정합니다. "
        "다만 오른쪽 사이드바에서 원문 형식 조건(괄호 속 방법명)을 엄격 적용할 수 있습니다."
    )

    col1, col2 = st.columns(2)
    with col1:
        m1 = st.selectbox("문장 (1)에서 선택한 설명 방법", ["선택 안 함"] + METHODS, key=f"m1-{set_no}")
        s1 = st.text_area("문장 (1)", height=150, key=f"s1-{set_no}")
    with col2:
        m2 = st.selectbox("문장 (2)에서 선택한 설명 방법", ["선택 안 함"] + METHODS, key=f"m2-{set_no}")
        s2 = st.text_area("문장 (2)", height=150, key=f"s2-{set_no}")

    if st.button("2번 채점", type="primary"):
        result = grade_q2(
            set_no,
            s1,
            None if m1 == "선택 안 함" else m1,
            s2,
            None if m2 == "선택 안 함" else m2,
            require_label=require_label,
        )
        st.subheader("채점 결과")
        st.write(f"전체 조건: **{yesno(result['overall'])}**")
        st.write(f"- 서로 다른 2가지 설명 방법: **{yesno(result['different_methods'])}**")
        if set_no in (2, 3):
            st.write(f"- 두 문장의 논리적 흐름: **{yesno(result['coherence_ok'])}**")
        show_q2_sentence_result("문장 (1)", result["sentence1"])
        show_q2_sentence_result("문장 (2)", result["sentence2"])

    show_models(set_no)

else:
    st.markdown("### 영상 기획안: 시각·청각 요소 + 효과")
    visual = st.text_area("시각 요소(Ⓐ)", height=110, key=f"v-{set_no}")
    visual_effect = st.text_area("시각 요소(Ⓐ)의 효과", height=110, key=f"ve-{set_no}")
    audio = st.text_area("청각 요소(Ⓑ)", height=110, key=f"a-{set_no}")
    audio_effect = st.text_area("청각 요소(Ⓑ)의 효과", height=110, key=f"ae-{set_no}")

    if st.button("3번 채점", type="primary"):
        show_q3_result(set_no, grade_q3(set_no, visual, visual_effect, audio, audio_effect))

    show_models(set_no)

st.divider()
st.markdown(
    """
### 자동 채점 로직 요약

- **1번:** 필수 의미 요소 → 유사 표현 → 반대 개념/오개념 → 최종 판정
- **2번:** 본문 근거 → 실제 설명 방법 특성 → 선택한 방법과의 일치 → 서로 다른 방법 여부 → 결론 방향 → 2·3세트 논리적 흐름
- **3번:** 본문 핵심 특성 → 시각/청각 구현 → 효과와 앞 요소의 연결 → 효과의 본문 근거 → 오개념/반대 방향
- **오개념 방지:** 한 개념의 특성을 다른 개념에 붙이면 해당 항목을 통과시키지 않음
- **정확한 용어보다 의미 우선:** 단, 원문 형식 조건을 엄격 적용하고 싶을 때는 사이드바 옵션을 켤 수 있음
"""
)

st.warning(
    "이 앱은 규칙 기반 채점기이므로 예상하지 못한 창의적 표현이나 복합문을 완벽하게 해석할 수는 없습니다. "
    "실제 정기시험 최종 점수 확정 전에는 '미통과/경계' 답안을 교사가 재검토하는 방식이 안전합니다."
)
