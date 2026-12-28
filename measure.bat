@echo off
cd /d "%~dp0"
where ollama >nul 2>nul && (
  ollama list | findstr /c:"nomic-embed-text" >nul || (
    echo Downloading the search model, about 270 MB. This happens once.
    ollama pull nomic-embed-text
  )
)
py evaluate.py %*
pause
