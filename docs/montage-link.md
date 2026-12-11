# Montage: viral reel के link से गाना

Montage बनाते समय **Song / music** में तीन रास्ते हैं:

1. **गाना चुनें** — mp3 / m4a / reel का mp4 upload करें।
2. **Library का music** — पहले से रखा गाना।
3. **🔗 Reel / Short का link** — Instagram reel, YouTube Short, Facebook, X, Threads, Moj, ShareChat, SoundCloud वगैरह का public link डालें → "🎵 Audio लें"। Server उसी link से audio निकालता है (yt-dlp), Library के Music में रखता है और montage उसी के beat पर बनता है।

Link से गाना लेने पर **Silent export** अपने-आप चालू हो जाता है और वही link "गाने का app link" में भर जाता है: video बिना आवाज़ के बनेगा, और editor बताएगा कि Instagram / YouTube app में गाना किस सेकंड से लगाना है। Trending गाने का copyright उसके मालिक का है — उसे सीधे video में जलाकर (burn करके) upload करने पर claim आ सकता है।

## Instagram login माँगे तो

कुछ reels बिना login नहीं खुलतीं। तब:

1. अपने browser में Instagram पर login करें।
2. Extension **Get cookies.txt LOCALLY** लगाएँ (Chrome: https://chromewebstore.google.com/search/get%20cookies.txt%20locally) और instagram.com पर उससे `cookies.txt` export करें।
3. फ़ाइल server पर इस नाम से रखें: `/srv/studio/data/ytdlp-cookies.txt`
   (WinSCP / `scp cookies.txt prashant@192.168.1.31:/srv/studio/data/ytdlp-cookies.txt`)
4. बस — अगले link से यह अपने-आप इस्तेमाल होगी (restart की ज़रूरत नहीं)।

Cookies आपका login हैं: यह फ़ाइल किसी को न दें। चाहें तो एक अलग Instagram account की cookies इस्तेमाल करें।
