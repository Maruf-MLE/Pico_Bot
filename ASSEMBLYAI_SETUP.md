# AssemblyAI Setup Guide (বাংলা)

## কী করা হয়েছে?

আপনার Pico bot এ **AssemblyAI** integrate করা হয়েছে যা **দ্রুত এবং free** transcription দেয়।

### সিস্টেম কীভাবে কাজ করে:

```
অডিও আসলে → প্রথমে AssemblyAI চেষ্টা করবে (দ্রুত, streaming)
              ↓
              যদি AssemblyAI fail করে বা API key না থাকে
              ↓
              Gemini ব্যবহার করবে (fallback)
```

**বিশেষ নোট**: Bengali (bn-BD) এর জন্য সরাসরি Gemini ব্যবহার হবে কারণ AssemblyAI Bengali support করে না।

---

## Setup করুন (5 মিনিট)

### ধাপ ১: AssemblyAI Account তৈরি করুন

1. **ব্রাউজারে যান**: https://www.assemblyai.com/dashboard/signup
2. আপনার email দিয়ে signup করুন (Google/GitHub দিয়েও করতে পারেন)
3. **কোনো credit card লাগবে না!** ✅

### ধাপ ২: API Key কপি করুন

1. Signup করার পর আপনাকে Dashboard এ নিয়ে যাবে
2. উপরে **"API Keys"** সেকশনে দেখবেন
3. আপনার API key দেখাবে (যেমন: `abc123def456...`)
4. **Copy** বাটনে ক্লিক করে key কপি করুন

### ধাপ ৩: .env ফাইলে API Key যোগ করুন

1. আপনার `G:\Pico bot\server\.env` ফাইল খুলুন
2. এই লাইনটি খুঁজুন:
   ```bash
   ASSEMBLYAI_API_KEY=your-assemblyai-api-key-here
   ```
3. `your-assemblyai-api-key-here` এর জায়গায় আপনার কপি করা API key paste করুন:
   ```bash
   ASSEMBLYAI_API_KEY=abc123def456...
   ```
4. ফাইল save করুন

### ধাপ ৪: Server Restart করুন

```powershell
# Stop server (Ctrl+C)
# Start again:
python -m uvicorn app.main:app --reload
```

### ধাপ ৫: Test করুন

এখন আপনার client থেকে audio record করুন। Server logs এ দেখবেন:

```
INFO: AssemblyAI client initialized successfully
INFO: Transcription via assemblyai: 45 chars
```

---

## কী কী Features পাবেন?

### ✅ AssemblyAI দিয়ে (English এর জন্য):
- **দ্রুত transcription** (~1-2 সেকেন্ড)
- **99 টা language support** (English, Spanish, French, etc.)
- **$50 free credit** = প্রায় 700 ঘণ্টা transcription
- **Real-time streaming capable**

### ✅ Gemini Fallback (Bengali এর জন্য):
- **Bengali (bn-BD) support** ✅
- **Automatic fallback** যদি AssemblyAI fail করে
- **আপনার existing Google API key** ব্যবহার করবে

---

## কীভাবে কাজ করে?

### Scenario 1: English Audio (language_code="en-US")
```
1. AssemblyAI try করবে → Success! → দ্রুত result
   Log: "Transcription via assemblyai: 45 chars"
```

### Scenario 2: Bengali Audio (language_code="bn-BD")
```
1. Bengali detect করবে → Gemini ব্যবহার করবে
   Log: "Bengali detected - using Gemini"
```

### Scenario 3: AssemblyAI API Key নেই
```
1. AssemblyAI try করবে → Fail (no API key)
2. Automatically Gemini ব্যবহার করবে
   Log: "AssemblyAI failed, falling back to Gemini"
```

---

## Troubleshooting

### ❌ Error: "ASSEMBLYAI_API_KEY not configured"

**সমাধান:**
1. `.env` ফাইলে `ASSEMBLYAI_API_KEY` যোগ করেছেন কিনা check করুন
2. Server restart করুন

### ❌ Error: "AssemblyAI transcription failed"

**সমাধান:**
- কোনো সমস্যা নেই! Automatically Gemini ব্যবহার হবে
- Server logs check করুন কোন service ব্যবহার হচ্ছে

### ⚠️ Bengali transcription slow

**কারণ:**
- Bengali এর জন্য Gemini ব্যবহার হয়, AssemblyAI নয়
- Gemini একটু ধীর (2-5 সেকেন্ড)

**সমাধান:**
- এটাই best option Bengali এর জন্য
- AssemblyAI Bengali support করে না

---

## Credit & Pricing

### AssemblyAI Free Tier:
- **$50 free credit** signup করলেই পাবেন
- প্রায় **700 ঘণ্টা** transcription
- প্রতি ঘণ্টায় **$0.07** (credit শেষ হলে)
- **কোনো credit card লাগবে না** signup এর জন্য

### কতদিন চলবে?
আপনার bot প্রতিদিন 100টা audio process করলে (প্রতিটা 5 সেকেন্ড):
- প্রতিদিন = 100 × 5 সেকেন্ড = 500 সেকেন্ড = 8.3 মিনিট
- $50 credit = 700 ঘণ্টা = 42,000 মিনিট
- **চলবে প্রায় 5000+ দিন!** 🎉

---

## Performance Comparison

| Feature | AssemblyAI | Gemini | Google Speech V2 |
|---------|------------|--------|------------------|
| **Speed** | ⚡ 1-2s | 🐢 2-5s | ⚡ 0.5-1.5s |
| **Bengali Support** | ❌ No | ✅ Yes | ✅ Yes |
| **Free Tier** | ✅ $50 credit | ✅ Via Google API | ⚠️ Needs CC |
| **Setup** | 🟢 Easy | 🟢 Already done | 🔴 Complex |
| **Streaming** | ✅ Yes | ❌ No | ✅ Yes |

---

## Next Steps

### এখন করুন:
1. ✅ AssemblyAI signup করুন
2. ✅ API key `.env` তে add করুন
3. ✅ Server restart করুন
4. ✅ Test করুন English audio দিয়ে
5. ✅ Test করুন Bengali audio দিয়ে (Gemini fallback)

### পরে করতে পারেন (Optional):
- AssemblyAI Dashboard দেখুন usage track করতে
- Different languages test করুন (Spanish, French, etc.)
- Real-time streaming implement করুন (যদি চান)

---

## কোনো সমস্যা হলে?

### Log দেখুন:
```powershell
# Server start করার সময় দেখবেন:
INFO: AssemblyAI client initialized successfully

# Audio transcribe করার সময়:
INFO: Transcription via assemblyai: 45 chars
# অথবা
INFO: Bengali detected - using Gemini
# অথবা
WARNING: AssemblyAI failed, falling back to Gemini
```

### আমাকে জানান:
যদি কোনো error আসে, server logs screenshot নিয়ে জানাবেন। আমি help করব!

---

## Summary

✅ **Install করা হয়েছে**: AssemblyAI SDK  
✅ **Code লেখা হয়েছে**: Smart fallback system (AssemblyAI → Gemini)  
✅ **Config করা হয়েছে**: `.env` এ API key field যোগ করা হয়েছে  
✅ **Bengali support আছে**: Gemini fallback দিয়ে  

**এখন শুধু AssemblyAI API key নিয়ে `.env` তে add করুন এবং test করুন!** 🚀
