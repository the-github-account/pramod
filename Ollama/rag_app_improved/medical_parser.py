from explanations import get_acronym_info
def parse_medical_report(text):
    # simplistic: extract words starting with capital letters
    words=set([w for w in text.split() if w.isalpha() and w[0].isupper()])
    tests=[]
    for w in list(words)[:10]:
        info=get_acronym_info(w)
        tests.append({"test":w,"value":None,"unit":"","ref_low":None,"ref_high":None,
                      "flag":"","full_form":info["full_form"],"explanation":info["explanation"]})
    return {"tests":tests,"summary":"Auto summary","disclaimer":"Not medical advice."}
