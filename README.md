# EmuPico8

Emulador mínimo de cartuchos `.p8` do PICO-8, em um único arquivo Python, com vídeo, som e save.

## Como usar

```
pip install -r requirements.txt
python emu.py cartucho.p8
```

No Windows, também dá para arrastar o `.p8` para cima do `jogar.bat`. Sem cartucho, ele abre uma janela para escolher o arquivo.

| Opção | Efeito |
| :--- | :--- |
| `--scale N` | tamanho da janela (padrão 4) |
| `--mute` | sem som |

| Tecla | Função |
| :--- | :--- |
| Setas | direcional |
| `Z` `C` `N` | 🅾️ |
| `X` `V` `M` | ❎ |
| `Enter` `P` | menu |
| `F5` | reiniciar |
| `Esc` | sair |

O progresso fica em um arquivo `.sav.json` ao lado do cartucho.

## Limites

Não é um emulador completo. `fillp`, `clip` e `tline` não funcionam, e o acesso à memória (`peek`, `poke`, `memcpy`) é parcial. Ele foi feito para rodar estes jogos:

- [Eco de Hélios](https://github.com/flnascimento/EcoDeHelios)
- [Lumi e o Farol Apagado](https://github.com/flnascimento/LumiEOFarolApagado)
- [A Aventura de Tobi](https://github.com/flnascimento/AAventuraDeTobi)

Projeto independente, sem ligação com a Lexaloffle, criadora do PICO-8.
