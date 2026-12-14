import asyncio, json, sys, urllib.request
sys.path.insert(0, "/Users/ios/Desktop/negroni/sigu-egouvernance/backend")
from app.seed import MOT_DE_PASSE_DEMO
from cdp import captures

API, WEB = "http://localhost:8011", "http://localhost:5174"
req = urllib.request.Request(API + "/api/v1/auth/login", method="POST", headers={"Content-Type": "application/json"},
                             data=json.dumps({"email": "admin@commune.ma", "password": MOT_DE_PASSE_DEMO}).encode())
session = urllib.request.urlopen(req).read().decode()
CLIC_PROJET = "document.querySelector('tr.clic').click()"
CLIC_SABLE = "document.querySelectorAll('button.btn.small')[0].click()"
CITOYEN = """(async()=>{const t=document.querySelector('textarea');const set=Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype,'value').set;
set.call(t,'salam, zbel ma tjma3ch hadi simana f zan9a dyalna, ri7a khayba w khatar 3la drari');t.dispatchEvent(new Event('input',{bubbles:true}));
await new Promise(r=>setTimeout(r,300));document.querySelector('form button.btn').click();})()"""
PAGES = [
    ("01_tableau", "/", None),
    ("02_indicateur", "/indicateurs/3", None),
    ("03_projets", "/projets", CLIC_PROJET),
    ("04_reclamations", "/reclamations", None),
    ("05_evaluation", "/evaluation", None),
    ("06_ia", "/ia", None),
    ("07_citoyen", "/citoyen", CITOYEN),
]
seules = sys.argv[1:]
asyncio.run(captures(WEB, session, "captures", [p for p in PAGES if not seules or p[0] in seules]))
