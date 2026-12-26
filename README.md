# नेपाली पात्रो Plus — Live Data (GitHub Actions)

सुन/चाँदी (Fenegosida), विदेशी विनिमय (NRB), पेट्रोलियम (NOC) र नेपाली समाचार (RSS) को डेटा GitHub Actions ले तानेर `output/*.json` मा सेभ गर्छ।

## आउटपुट फाइलहरू
- `output/gold.json` — सुन/चाँदी दर (Fenegosida)
- `output/forex.json` — विदेशी विनिमय दर (NRB)
- `output/petrol.json` — पेट्रोल, डिजेल, मट्टितेल र ग्यास दर (NOC)
- `output/news.json` — ताजा नेपाली समाचार (`imgUrl` सहित)

## तालिका (नेपाली समय — NPT / UTC+05:45)

| डेटा | Workflow | स्क्रिप्ट | समय | अन्तराल | दिनमा |
| --- | --- | --- | --- | --- | --- |
| समाचार | `scrape-news.yml` | `scripts/scrape_news.py` | बिहान ५:०० AM – राति १०:०० PM | हरेक ३० मिनेट | ३५ पटक |
| विदेशी विनिमय (Forex) | `update-data.yml` | `scripts/fetch-gold-forex-petrol.mjs forex` | बिहान ६:०० AM – बेलुका ५:०० PM | हरेक १ घण्टा | १२ पटक |
| सुन/चाँदी (Gold/Silver) | `update-data.yml` | `scripts/fetch-gold-forex-petrol.mjs gold` | बिहान ९:०० AM – दिउँसो १२:०० PM | हरेक ३० मिनेट | ७ पटक |
| पेट्रोलियम (Petrol) | `update-data.yml` | `scripts/fetch-gold-forex-petrol.mjs petrol` | बिहान ५:०० AM – दिउँसो १२:०० PM | हरेक १ घण्टा | ८ पटक |

> GitHub Actions को `schedule` (cron) free tier मा कहिलेकाहीं ढिलो वा skip हुन सक्छ। ठ्याक्कै समयमा चलाउनुपरे `workflow_dispatch` लाई बाह्य scheduler (जस्तै `cron-job.org`) बाट trigger गर्न सकिन्छ।

## सेटअप (एक पटक)
1. **Settings → Actions → General → Workflow permissions** → **Read and write permissions** छान्नुहोस्।
2. **Actions** ट्याबमा **Update prices** र **Scrape Nepali News** खोलेर *Run workflow* थिच्दा तीनैवटा दर / समाचार तुरुन्तै अपडेट हुन्छन्।

## नोट
- डेटामा परिवर्तन भए मात्र `output/*.json` commit हुन्छ (नभए skip हुन्छ)।
- `fetch-gold-forex-petrol.mjs` मा target नदिँदा (`node scripts/fetch-gold-forex-petrol.mjs`) तीनैवटा स्रोत चल्छन्; कुनै एक स्रोत fail भए पनि बाँकी अपडेट भइरहन्छन्।
- अपडेटपछि `cdn.jsdelivr.net` cache purge गर्ने प्रयास हुन्छ (`raw.githubusercontent.com` मा करिब ५ मिनेटभित्र नयाँ डेटा देखिन्छ)।
