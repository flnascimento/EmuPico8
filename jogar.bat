@echo off
rem Arraste um cartucho .p8 para ca, ou abra e escolha o arquivo.
python "%~dp0emu.py" %*
if errorlevel 1 pause
