import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
from ulh.engine import analyze, convert_text, typed_target

def conv(t, **k):
    a = analyze(t, **k); return a.converted if a.edits else t

CASES = [
 # (input, expected, note)
 ("O'zbekiston shahar chiroyli, g'oya", "Özbekiston şahar çiroyli, ğoya"),
 ("O‘zbek tili — bizning g`ururimiz", "Özbek tili — bizning ğururimiz"),
 ("SHAHAR CHIROYLI O'ZBEKISTON", "ŞAHAR ÇIROYLI ÖZBEKISTON"),
 ("Men maktabga bordim, shu yerda choy ichdim. Ko'p yaxshi.", "Men maktabga bordim, şu yerda çoy içdim. Köp yaxşi."),
 # English / foreign must stay untouched
 ("She should check the church shop and the children's chess", "She should check the church shop and the children's chess"),
 ("Don't forget: who's coming? It's O'Brien's show.", "Don't forget: who's coming? It's O'Brien's show."),
 ("Schule und Chaos in der Nähe", "Schule und Chaos in der Nähe"),
 # URLs / emails / paths / identifiers
 ("Sayt: https://shop.uz/choy?x=g'o va www.chorsu.uz, info@shahar.uz", "Sayt: https://shop.uz/choy?x=g'o va www.chorsu.uz, info@shahar.uz"),
 ("Menga shahar.uz saytini ko'rsating", "Menga shahar.uz saytini körsating"),
 ("Men PowerShell va SharePoint bilan ishlayman, sha256 hamda bash_profile fayllari uchun shu yerda", "Men PowerShell va SharePoint bilan işlayman, sha256 hamda bash_profile fayllari uçun şu yerda"),
 ("Sh.Mirziyoyev bilan uchrashuv @shahzod #Chorsu", "Ş.Mirziyoyev bilan uçraşuv @shahzod #Chorsu"),
 # Cyrillic Uzbek
 ("Ўзбекистон шаҳри чиройли, ғоя", "Özbekiston şahri çiroyli, ğoya"),
 ("Мен мактабга бордим. Ёзда чой ичдик, Шавкат ва Ғайрат.", "Men maktabga bordim. Yozda çoy içdik, Şavkat va Ğayrat."),
 ("ЎЗБЕКИСТОН ЭЛИ", "ÖZBEKISTON ELI"),
 # Russian must stay
 ("Привет! Это обычный русский текст про школу и чай, щука.", "Привет! Это обычный русский текст про школу и чай, щука."),
 # Uzbek cyr with embedded Russian phrase
 ("Бу ҳужжат учун справка о доходах керак, шаҳар ҳокимияти", "Bu hujjat uçun справка о доходах kerak, şahar hokimiyati"),
]
bad = 0
for src, exp in CASES:
    got = conv(src)
    ok = got == exp
    bad += not ok
    print(("OK  " if ok else "FAIL"), src[:60].replace("\n"," "), "" if ok else f"\n     got: {got}\n     exp: {exp}")
    a = analyze(src); 
    print("     ->", a.lang, "conf" if a.confident else "unsure", a.detail)

# typed_target (live typing safety net)
for chunk, exp in [("shahar,", "şahar,"), ("should", "should"), ("www.shop.com", "www.shop.com"), ("school", "school"), ("O'zbek", "Özbek"), ("who's", "who's")]:
    got = typed_target(chunk); ok = got == exp; bad += not ok
    print(("OK  " if ok else "FAIL"), "typed", chunk, "->", got)
print("failures:", bad)
sys.exit(1 if bad else 0)
