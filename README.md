# Nepali Patro — live prices on GitHub

सुन/चाँदी (Fenegosida), विदेशी विनिमय (NRB) र पेट्रोलियम (NOC) को दर GitHub Actions ले तानेर
`patro/data/*.json` मा राख्छ। `index.html` त्यही फाइल पढ्छ (एउटै साइट भएकाले CORS को समस्या हुँदैन)।

## सेटअप (एक पटक)
1. यो पूरै फोल्डर GitHub repo मा push गर्नुहोस्।
2. Settings → Pages → Source: *Deploy from a branch* → `main` / root। साइट `https://USER.github.io/REPO/patro/` मा खुल्छ।
3. Settings → Actions → General → *Workflow permissions* → **Read and write permissions**।
4. Actions ट्याबमा **Update prices** → *Run workflow* थिचेर पहिलो पटक चलाउनुहोस्। त्यसपछि हरेक ३० मिनेटमा आफैं चल्छ।

पहिलो पटक चलेपछि `data/*.json` मा `"live": true` हुन्छ र पेजमा LIVE देखिन्छ।
NOC ले GitHub को सर्भरलाई block गरे पेट्रोलको फाइल अपडेट हुँदैन (सेभ गरिएको दर रहन्छ); बाँकी दुई चलिरहन्छन्।
