import re
def normalize(text):
    return re.sub(r"[\u064b-\u065fـ]","",text).translate(str.maketrans("أإآى","اااي"))
def hybrid(text, label):
    t=normalize(text)
    if re.search(r"(ما|مو|مب)\s+(قصر|قصرت|فيه مشكلة|عندي شكوى)",t):
        return "positive" if "قصر" in t else "neutral"
    if re.search(r"(ما|مو|مب|ماني)\s+(راضي|مبسوط|زين|وصل|رد|اشتغل|انحل)",t):
        return "negative"
    if re.search(r"\b(سحبوا علي|طفشت|يماطلون|ماطلوا|انلطعت|متوهق|غثوني)\b",t):
        return "negative"
    return label
