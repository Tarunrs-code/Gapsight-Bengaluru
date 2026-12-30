/* Page translation: English text | Kannada | Hindi. Add a line to translate more. */
(() => {
const ROWS = `
Alerts|ಎಚ್ಚರಿಕೆಗಳು|सूचनाएँ
Sign out|ಸೈನ್ ಔಟ್|साइन आउट
Citizen|ನಾಗರಿಕ|नागरिक
Ward officer|ವಾರ್ಡ್ ಅಧಿಕಾರಿ|वार्ड अधिकारी
City admin|ನಗರ ನಿರ್ವಾಹಕ|नगर प्रशासक
City administrator|ನಗರ ನಿರ್ವಾಹಕ|नगर प्रशासक
Report it. Track it. See where the city needs help.|ವರದಿ ಮಾಡಿ. ಪ್ರಗತಿ ನೋಡಿ. ನಗರಕ್ಕೆ ಎಲ್ಲಿ ನೆರವು ಬೇಕೆಂದು ತಿಳಿಯಿರಿ.|दर्ज करें। नज़र रखें। देखें शहर को कहाँ मदद चाहिए।
Create a citizen account|ನಾಗರಿಕ ಖಾತೆ ರಚಿಸಿ|नागरिक खाता बनाएँ
Full name|ಪೂರ್ಣ ಹೆಸರು|पूरा नाम
Email|ಇಮೇಲ್|ईमेल
Password|ಪಾಸ್‌ವರ್ಡ್|पासवर्ड
Phone|ಫೋನ್|फ़ोन
Create account|ಖಾತೆ ರಚಿಸಿ|खाता बनाएँ
Your ward, your voice|ನಿಮ್ಮ ವಾರ್ಡ್, ನಿಮ್ಮ ಧ್ವನಿ|आपका वार्ड, आपकी आवाज़
Report an issue|ಸಮಸ್ಯೆ ವರದಿ ಮಾಡಿ|समस्या दर्ज करें
My complaints|ನನ್ನ ದೂರುಗಳು|मेरी शिकायतें
Bengaluru zones|ಬೆಂಗಳೂರು ವಲಯಗಳು|बेंगलुरु ज़ोन
What is the problem?|ಸಮಸ್ಯೆ ಏನು?|समस्या क्या है?
Category|ವರ್ಗ|श्रेणी
Ward|ವಾರ್ಡ್|वार्ड
Describe the issue|ಸಮಸ್ಯೆಯನ್ನು ವಿವರಿಸಿ|समस्या बताएँ
Landmark or street|ಗುರುತು ಅಥವಾ ರಸ್ತೆ|पहचान-स्थल या सड़क
Photo|ಫೋಟೋ|फ़ोटो
Submit complaint|ದೂರು ಸಲ್ಲಿಸಿ|शिकायत भेजें
Use my location|ನನ್ನ ಸ್ಥಳ ಬಳಸಿ|मेरा स्थान उपयोग करें
View progress|ಪ್ರಗತಿ ನೋಡಿ|प्रगति देखें
Not fixed - reopen|ಸರಿಯಾಗಿಲ್ಲ - ಮತ್ತೆ ತೆರೆಯಿರಿ|ठीक नहीं हुआ - फिर खोलें
Ward officer desk|ವಾರ್ಡ್ ಅಧಿಕಾರಿ ವಿಭಾಗ|वार्ड अधिकारी डेस्क
City command centre|ನಗರ ನಿಯಂತ್ರಣ ಕೇಂದ್ರ|नगर कमान केंद्र
My queue|ನನ್ನ ಸರದಿ|मेरी कतार
With city admin|ನಗರ ನಿರ್ವಾಹಕರ ಬಳಿ|नगर प्रशासक के पास
My wards map|ನನ್ನ ವಾರ್ಡ್ ನಕ್ಷೆ|मेरे वार्ड का नक्शा
Zone map|ವಲಯ ನಕ್ಷೆ|ज़ोन नक्शा
Complaints|ದೂರುಗಳು|शिकायतें
Analytics|ವಿಶ್ಲೇಷಣೆ|विश्लेषण
Ward officers|ವಾರ್ಡ್ ಅಧಿಕಾರಿಗಳು|वार्ड अधिकारी
Zone rules|ವಲಯ ನಿಯಮಗಳು|ज़ोन नियम
Open complaints|ಬಾಕಿ ದೂರುಗಳು|खुली शिकायतें
Resolved|ಪರಿಹರಿಸಲಾಗಿದೆ|हल हो गया
Submitted|ಸಲ್ಲಿಸಲಾಗಿದೆ|दर्ज
Under Review|ಪರಿಶೀಲನೆಯಲ್ಲಿದೆ|जाँच में
In Progress|ಕೆಲಸ ನಡೆಯುತ್ತಿದೆ|काम जारी
Rejected|ತಿರಸ್ಕರಿಸಲಾಗಿದೆ|अस्वीकृत
Reopened|ಮತ್ತೆ ತೆರೆಯಲಾಗಿದೆ|फिर खोला गया
HIGH|ಹೆಚ್ಚು|उच्च
MEDIUM|ಮಧ್ಯಮ|मध्यम
LOW|ಕಡಿಮೆ|निम्न
Status|ಸ್ಥಿತಿ|स्थिति
Priority|ಆದ್ಯತೆ|प्राथमिकता
Issue|ಸಮಸ್ಯೆ|समस्या
Handled by|ನಿರ್ವಹಿಸುವವರು|किसके पास
Reported|ವರದಿಯಾದ ಸಮಯ|दर्ज होने का समय
Update complaint|ದೂರು ನವೀಕರಿಸಿ|शिकायत अपडेट करें
Note to citizen|ನಾಗರಿಕರಿಗೆ ಟಿಪ್ಪಣಿ|नागरिक के लिए नोट
Save update|ನವೀಕರಣ ಉಳಿಸಿ|अपडेट सहेजें
Draft with AI|AI ಕರಡು|AI से मसौदा
Escalate to city admin|ನಗರ ನಿರ್ವಾಹಕರಿಗೆ ಕಳುಹಿಸಿ|नगर प्रशासक को भेजें
Return to ward officer|ವಾರ್ಡ್ ಅಧಿಕಾರಿಗೆ ಮರಳಿಸಿ|वार्ड अधिकारी को लौटाएँ
History|ಇತಿಹಾಸ|इतिहास
Close|ಮುಚ್ಚಿ|बंद करें
Ward summary (AI)|ವಾರ್ಡ್ ಸಾರಾಂಶ (AI)|वार्ड सारांश (AI)
Summarise|ಸಾರಾಂಶ ನೀಡಿ|सारांश दें
Rising hotspots (last 7 days)|ಹೆಚ್ಚುತ್ತಿರುವ ಸಮಸ್ಯೆಗಳು (ಕಳೆದ 7 ದಿನ)|बढ़ती समस्याएँ (पिछले 7 दिन)
Export CSV|CSV ಡೌನ್‌ಲೋಡ್|CSV डाउनलोड
Add a ward officer|ವಾರ್ಡ್ ಅಧಿಕಾರಿ ಸೇರಿಸಿ|वार्ड अधिकारी जोड़ें
Create officer|ಅಧಿಕಾರಿ ರಚಿಸಿ|अधिकारी बनाएँ
Irrelevant photo|ಸಂಬಂಧವಿಲ್ಲದ ಫೋಟೋ|असंबंधित फ़ोटो
Save rules|ನಿಯಮ ಉಳಿಸಿ|नियम सहेजें
Roads & potholes|ರಸ್ತೆ ಮತ್ತು ಗುಂಡಿಗಳು|सड़क और गड्ढे
Water supply|ನೀರು ಸರಬರಾಜು|जल आपूर्ति
Sewage & drainage|ಒಳಚರಂಡಿ|सीवर और नाली
Garbage & sanitation|ಕಸ ಮತ್ತು ನೈರ್ಮಲ್ಯ|कचरा और सफ़ाई
Streetlights & electricity|ಬೀದಿ ದೀಪ ಮತ್ತು ವಿದ್ಯುತ್|स्ट्रीटलाइट और बिजली
Healthcare facility|ಆರೋಗ್ಯ ಕೇಂದ್ರ|स्वास्थ्य केंद्र
School / education|ಶಾಲೆ / ಶಿಕ್ಷಣ|स्कूल / शिक्षा
Public toilets|ಸಾರ್ವಜನಿಕ ಶೌಚಾಲಯ|सार्वजनिक शौचालय
Parks & public spaces|ಉದ್ಯಾನ ಮತ್ತು ಸಾರ್ವಜನಿಕ ಸ್ಥಳ|पार्क और सार्वजनिक स्थल
Footpaths & encroachment|ಪಾದಚಾರಿ ಮಾರ್ಗ ಮತ್ತು ಒತ್ತುವರಿ|फ़ुटपाथ और अतिक्रमण
Other|ಇತರೆ|अन्य
Choose...|ಆಯ್ಕೆಮಾಡಿ...|चुनें...
Open|ಬಾಕಿ|खुली
All statuses|ಎಲ್ಲಾ ಸ್ಥಿತಿಗಳು|सभी स्थितियाँ
Any priority|ಯಾವುದೇ ಆದ್ಯತೆ|कोई भी प्राथमिकता
Any category|ಯಾವುದೇ ವರ್ಗ|कोई भी श्रेणी
All my wards|ನನ್ನ ಎಲ್ಲಾ ವಾರ್ಡ್‌ಗಳು|मेरे सभी वार्ड
All complaints|ಎಲ್ಲಾ ದೂರುಗಳು|सभी शिकायतें
With ward officers|ವಾರ್ಡ್ ಅಧಿಕಾರಿಗಳ ಬಳಿ|वार्ड अधिकारियों के पास
Escalated - with city admin|ನಗರ ನಿರ್ವಾಹಕರಿಗೆ ಕಳುಹಿಸಿದವು|नगर प्रशासक को भेजी गई
Type or pick on the map|ಟೈಪ್ ಮಾಡಿ ಅಥವಾ ನಕ್ಷೆಯಲ್ಲಿ ಆರಿಸಿ|लिखें या नक्शे पर चुनें
Start typing a ward name|ವಾರ್ಡ್ ಹೆಸರು ಟೈಪ್ ಮಾಡಿ|वार्ड का नाम लिखें
Search ID, text, ward|ಐಡಿ, ಪಠ್ಯ, ವಾರ್ಡ್ ಹುಡುಕಿ|आईडी, शब्द, वार्ड खोजें
Filter wards|ವಾರ್ಡ್ ಹುಡುಕಿ|वार्ड खोजें
e.g. needs BESCOM / BWSSB / large budget|ಉದಾ: BESCOM / BWSSB / ದೊಡ್ಡ ಅನುದಾನ ಬೇಕು|जैसे: BESCOM / BWSSB / बड़ा बजट चाहिए`;
let lang = "en";
try { lang = localStorage.getItem("lang") || "en"; } catch (_) {}
document.addEventListener("change", e => { if (e.target.id === "lang") { try { localStorage.setItem("lang", e.target.value); } catch (_) {} location.reload(); } });

if (!document.getElementById("lang")) {  // the login page already has one
  const s = document.createElement("select");
  s.id = "lang"; s.setAttribute("aria-label", "Language"); s.style.width = "auto";
  s.innerHTML = '<option value="en">English</option><option value="kn">ಕನ್ನಡ</option><option value="hi">हिन्दी</option>';
  s.value = lang;
  const bar = document.querySelector(".topbar"), card = document.querySelector(".auth-card");
  if (bar) bar.insertBefore(s, bar.querySelector(".bell")); else if (card) card.prepend(s);
}
const col = { kn: 1, hi: 2 }[lang];
if (!col) return;
document.documentElement.lang = lang;
const dict = new Map(ROWS.trim().split("\n").map(r => r.split("|")).map(r => [r[0], r[col]]));

const wards = new Map();
// Translates a label, also when followed by "(W001) ...", " | date" or ": ..." or led by "- ".
function lookup(text) {
  if (dict.has(text)) return dict.get(text);
  const m = text.match(/^(- )?(.*?)( \(W\d{3}\).*| \| .*|: .*| - .*)?$/);
  if (!m) return null;
  const name = dict.get(m[2]) || wards.get(m[2]);
  const tail = (m[3] || "").replace(/^(: | - )(.*)$/, (_, sep, t) => sep + (dict.get(t) || t));
  return name ? (m[1] || "") + name + tail : wards.get(text) || null;
}
function translate(root) {
  if (root.nodeType === 3) {
    const key = root.nodeValue.trim(), p = root.parentElement;
    if (!key || !p || p.closest("textarea,script,#lang")) return;
    const out = lookup(key);
    if (!out) return;
    // Keep the value the server expects when an <option> label changes.
    if (p.tagName === "OPTION" && !p.hasAttribute("value")) p.setAttribute("value", key);
    root.nodeValue = root.nodeValue.replace(key, () => out);
  } else if (root.nodeType === 1) {
    if (dict.has(root.placeholder)) root.placeholder = dict.get(root.placeholder);
    if (root.tagName === "OPTION" && root.parentElement && root.parentElement.tagName === "DATALIST") {
      const out = lookup(root.value);  // the (W001) code stays, so the form still works
      if (out) root.value = out;
    }
    root.childNodes.forEach(translate);
  }
}
translate(document.body);
new MutationObserver(list => list.forEach(m => m.addedNodes.forEach(translate)))
  .observe(document.body, { childList: true, subtree: true });
fetch("/static/js/wards_i18n.json").then(r => r.ok ? r.json() : {}).then(data => {
  Object.entries(data).forEach(([en, v]) => wards.set(en, v[col - 1]));
  translate(document.body);
}).catch(() => {});
})();