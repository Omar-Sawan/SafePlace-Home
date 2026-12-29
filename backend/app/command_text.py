"""Bounded spelling repair shared by speech and typed requests.
No fuzzy changes to short action words, numbers, room choice or negation.
"""
from dataclasses import dataclass
import re
import unicodedata

# Explicit common keyboard errors, not sound-alike guesses (on/off stay distinct).
SPELLINGS = {
 'clsoe':'close','cloose':'close','closse':'close','opne':'open','openn':'open',
 'trun':'turn','tuen':'turn','swich':'switch','swtich':'switch',
 'unlcok':'unlock','unlok':'unlock','lokc':'lock',
 'fann':'fan','conditoner':'conditioner','condtioner':'conditioner',
 'bedrom':'bedroom','bedromm':'bedroom','livng':'living',
 'ligth':'light','lgiht':'light','temprature':'temperature','temperture':'temperature',
 'humidty':'humidity','readng':'reading','readngs':'readings',
 'schdule':'schedule','shedule':'schedule','schedul':'schedule','scheduls':'schedules',
 'minuts':'minutes','minites':'minutes','minues':'minutes','minut':'minute',
 'secnds':'seconds','secons':'seconds','aftr':'after',
 'المروحه':'المروحة','مروحه':'مروحة','التكيف':'التكييف','تكيف':'تكييف',
 'الصاله':'الصالة','التكييفف':'التكييف','شغّل':'شغل',
}

@dataclass(frozen=True)
class PreparedRequest:
    text: str
    corrections: list[dict]
    clarification: str = ''


def prepare_request(text):
    # Preserve meaningful punctuation/digits. Arabic diacritics are optional spelling.
    t=unicodedata.normalize('NFKC',text).casefold().replace('’',"'").replace('ـ','')
    t=re.sub('[\u064b-\u065f\u0670]','',t).translate(str.maketrans('أإآ','ااا'))
    fixes=[]
    def repair(match):
        word=match.group(0);replacement=SPELLINGS.get(word,word)
        if replacement!=word:fixes.append({'from':word,'to':replacement})
        return replacement
    t=re.sub(r"[^\W\d_]+",repair,t,flags=re.UNICODE)
    t=re.sub(r'\s+',' ',t).strip()
    # A condition, negation or alternatives cannot become a direct command by repair.
    protected=re.search(r"\b(?:don't|dont|cannot|can't|cant|never|not|no|if|unless|suppose)\b|(?:^|\s)(?:لا|مش|متقفلش|متفتحش|متشغلش|ماتشغلش|متطفيش|متقفل|متفتح|متشغل|ماتشغل|متطفي|لو|ماتقفل|ماتفتح)(?:\s|$)",t)
    actions=re.findall(r'\b(?:on|off|open|close|lock|unlock)\b|(?:^|\s)(?:شغل|طفي|اطفي|اقفل|افتح|اغلق)(?=\s|$)',t)
    question=''
    if protected:
        question='Please restate one direct request. Negation or conditions will not be guessed. / اكتب طلب واحد واضح بدون شرط أو نفي.'
    elif len(set(actions))>1 and re.search(r'\b(?:and|or|then)\b|(?:^|\s)(?:او|ثم|وبعدين)(?:\s|$)',t):
        question='Please send one action at a time. / ابعت امر واحد في كل مرة.'
    elif sum(bool(re.search(pattern,t)) for pattern in [
        r'\b(?:fans?|ac|air conditioner)\b|(?:ال)?مروحة|(?:ال)?تكييف',
        r'\b(?:doors?|locks?|unlock)\b|(?:ال)?باب|(?:^|\s)(?:ال)?قفل(?:\s|$)',
        r'\b(?:lights?|lamps?)\b|(?:ال)?لمبة|(?:ال)?لمبه',
    ])>1:
        # One verb can still name several targets: "Close the fan and the door".
        question='Please send one device request at a time. / ابعت طلب لجهاز واحد في كل مرة.'
    elif re.search(r'\b(?:turn|switch)\s+of\b',t):
        question='Did you mean turn ON or turn OFF? Please repeat the full request. / تقصد تشغيل ولا ايقاف؟'
    return PreparedRequest(t,fixes,question)
