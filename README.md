# Central de Mídia (v1.0)

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![Flask](https://img.shields.io/badge/Flask-Local%20Server-000000?logo=flask&logoColor=white)
![Windows](https://img.shields.io/badge/Plataforma-Windows%2010%2F11-0078D6?logo=windows&logoColor=white)
![Status](https://img.shields.io/badge/Vers%C3%A3o-1.0-22c55e)

Suíte desktop **100% local e open-source** para preparação de apresentações, documentos PDF, conversão de vídeo/áudio, downloads locais, separação de faixas por Inteligência Artificial e produção de vídeos karaokê — otimizada para rodar diretamente na CPU, sem necessidade de placa de vídeo dedicada.

## Download (Windows 64-bit)

[![Baixar Instalador v1.0.0](https://img.shields.io/badge/Baixar%20Instalador-Windows%20v1.0.0-22c55e?style=for-the-badge&logo=windows&logoColor=white)](https://github.com/Dogy12/central-de-midia/releases/download/v1.0.0/Setup_CentralDeMidia_v1.0.exe)

- **Download direto:** [Setup_CentralDeMidia_v1.0.exe](https://github.com/Dogy12/central-de-midia/releases/download/v1.0.0/Setup_CentralDeMidia_v1.0.exe)
- **Todas as versões:** [Página de Releases](https://github.com/Dogy12/central-de-midia/releases/latest)

> **Aviso do Windows SmartScreen:** por ser um software open-source sem certificado digital pago, o Windows pode exibir *"O Windows protegeu o computador"* na primeira execução. Clique em **Mais informações** → **Executar assim mesmo**.

---

## Módulos Integrados

| Aba | O que faz |
| :--- | :--- |
| **Slides (PDF/PPTX)** | Conversão offline entre PDF e PowerPoint com modo **Visual Fiel (HD)** para telões ou **Texto Editável**, com pré-visualização das páginas. |
| **Ferramentas PDF** | Juntar PDFs, organizar/girar/extrair páginas visualmente, comprimir em 3 níveis (Leve, Média 150 DPI, Forte 100 DPI) e exportar páginas para PNG/JPG. |
| **Vídeo & Áudio** | Conversão para MP4 padrão de telão (H.264 + AAC), corte rápido com marcação visual no player integrado e extração para MP3/WAV. |
| **Downloads** | Download de vídeos, áudios e playlists completas (YouTube, Instagram, Vimeo e outros) com atualização do `yt-dlp` em 1 clique. |
| **Separador IA** | Separação de vocais e instrumentos em 4 ou 6 faixas via **Demucs** + Combinador (Mixer) de playbacks com detecção de faixas silenciosas e envio direto para o karaokê. |
| **Estúdio Karaokê** | Prévia ao vivo 16:9, sincronização automática por IA (**stable-ts + faster-whisper CPU Turbo** em modo canto), efeito palavra por palavra (`\kf`), ajuste manual com pausa (`P`) e suporte a arquivos `.LRC`. |

### Recursos Globais
- **Personalização de Cores:** painel lateral com prévia em tempo real e exportação/importação de temas em JSON.
- **Painel de Diagnóstico ("Sobre"):** mostra ao vivo o status dos 4 motores (FFmpeg, yt-dlp, Demucs e IA Sync).
- **Histórico em SQLite + Limpeza Automática:** dados salvos em `%LOCALAPPDATA%\CentralDeMidia` e limpeza automática de temporários a cada abertura.
- **Execução Silenciosa:** processos em segundo plano sem abrir janelas de Prompt de Comando, com notificações flutuantes (Toast) e cancelamento seguro.

---

## Como Rodar pelo Código-Fonte (Windows)

### 1. Pré-requisitos
- **Python 3.10+** instalado no Windows
- **FFmpeg (`ffmpeg.exe`)** dentro da pasta `bin/` na raiz do projeto (necessário para *Vídeo & Áudio*, *Downloads*, *Separador IA* e *Estúdio Karaokê*)

### 2. Instalação
```bash
git clone [https://github.com/SEU-USUARIO/central-de-midia.git](https://github.com/SEU-USUARIO/central-de-midia.git)
cd central-de-midia
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

### 3. Executar
```bash
# Modo aplicativo desktop (PyWebView)
python app.py

# Modo navegador web (depuração em [http://127.0.0.1:5000](http://127.0.0.1:5000))
python app.py --browser
```

> **Motores de IA (Opcional):** O **Demucs** (Separador IA) e o **stable-ts + faster-whisper** (Estúdio Karaokê) não precisam ser instalados manualmente pelo terminal — basta clicar em **"Instalar IA"** dentro das respectivas abas no aplicativo.

---

## Documentação
O manual completo de operação (com passo a passo das 6 abas, fluxo do YouTube ao telão, atalhos de teclado e FAQ) está disponível em `docs/Manual_Central_de_Midia.docx`.

---

## Autoria e Créditos
- **Desenvolvimento:** Desenvolvido por **Dyogo** com auxílio de Inteligência Artificial (**Google Gemini**), utilizada como ferramenta de apoio em arquitetura, implementação e otimizações.
- **Tecnologias Open-Source Utilizadas:** Flask, PyWebView, PyMuPDF, python-pptx, FFmpeg, yt-dlp, Demucs, stable-ts e faster-whisper.