# Installing FFmpeg on Windows

## Quick Install Options

### Option 1: Using Chocolatey (Recommended - Easiest)

If you have Chocolatey installed:
```powershell
choco install ffmpeg
```

### Option 2: Using Scoop

If you have Scoop installed:
```powershell
scoop install ffmpeg
```

### Option 3: Manual Installation

1. **Download FFmpeg**
   - Go to https://www.gyan.dev/ffmpeg/builds/
   - Download: `ffmpeg-release-essentials.zip` (or the latest release)

2. **Extract the Archive**
   - Extract to a permanent location, e.g., `C:\ffmpeg`
   - You should have a structure like: `C:\ffmpeg\bin\ffmpeg.exe`

3. **Add to PATH**
   - Press `Win + X` and select "System"
   - Click "Advanced system settings"
   - Click "Environment Variables"
   - Under "System variables", find and select "Path"
   - Click "Edit"
   - Click "New"
   - Add: `C:\ffmpeg\bin` (or wherever you extracted it)
   - Click "OK" on all dialogs

4. **Verify Installation**
   Open a **new** PowerShell window and run:
   ```powershell
   ffmpeg -version
   ```
   
   You should see version information.

## After Installation

1. **Restart your terminal/IDE** - The PATH change requires a fresh shell
2. **Restart your FastAPI server** if it's running
3. **Test the audio endpoint** again

## Troubleshooting

### "ffmpeg not recognized" after installation
- Make sure you opened a **new** terminal window
- Verify the PATH was added correctly: `$env:Path -split ';' | Select-String ffmpeg`
- Restart your IDE/editor

### Still getting errors
- Check that `ffmpeg.exe` exists in the bin folder you added to PATH
- Try running with absolute path: `C:\ffmpeg\bin\ffmpeg.exe -version`

## Alternative: Install via winget (Windows 11)

```powershell
winget install ffmpeg
```

---

**After installing ffmpeg, restart your FastAPI server and try the audio recording again!**
