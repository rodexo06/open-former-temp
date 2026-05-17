# WSL + CUDA

## Objetivo

Este guia prepara o Normer para rodar no WSL com:

- embeddings em GPU via PyTorch CUDA;
- índice vetorial FAISS tentando subir para GPU em runtime;
- fallback automático para CPU quando o runtime GPU não estiver disponível.

## Requisitos

- WSL2 com uma distro Linux funcional.
- Driver NVIDIA no Windows já expondo CUDA ao WSL.
- Python 3.10 ou mais recente dentro do WSL.

## Passo a passo

### 1. Trabalhe dentro do filesystem Linux

Prefira clonar ou copiar o projeto para um caminho como:

```bash
mkdir -p ~/src
cd ~/src
git clone <seu-repo> open-normer
cd open-normer
```

Evite rodar a stack Python inteira em `/mnt/c/...` se estiver buscando melhor I/O.

### 2. Crie a venv

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
```

### 3. Instale as dependências base

```bash
pip install -r requirements.txt
```

### 4. Troque o PyTorch CPU por PyTorch com CUDA

As docs oficiais do PyTorch orientam escolher Linux + Pip + a versão de CUDA adequada ao ambiente. Em geral, use a versão CUDA mais recente suportada pelo seu setup.

Exemplo com CUDA 12.8:

```bash
pip uninstall -y torch torchvision torchaudio
pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu128
```

Se você preferir CUDA 12.6, troque o índice:

```bash
pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu126
```

### 5. Troque o FAISS CPU por um wheel com suporte GPU

O projeto continua compatível com `faiss-cpu`, mas o runtime agora tenta mover o índice para GPU quando o módulo `faiss` oferece `StandardGpuResources`.

Exemplo no WSL/Linux x86_64:

```bash
pip uninstall -y faiss-cpu
pip install faiss-gpu-cu12
```

### 6. Configure o runtime

Opcionalmente, force os dispositivos por ambiente:

```bash
export EMBEDDING_DEVICE=cuda
export VECTORSTORE_DEVICE=cuda
export VECTORSTORE_GPU_ID=0
```

Se não definir nada:

- embeddings preferem `cuda` e caem para `cpu` se necessário;
- o índice vetorial tenta usar GPU e cai para CPU se o módulo FAISS não suportar isso.

### 7. Verifique

```bash
python - <<'PY'
import torch
import faiss

print("torch", torch.__version__)
print("cuda_available", torch.cuda.is_available())
if torch.cuda.is_available():
    print("device_name", torch.cuda.get_device_name(0))
print("faiss_has_gpu", hasattr(faiss, "StandardGpuResources"))
PY
```

### 8. Rode a aplicação

```bash
source .venv/bin/activate
python -m streamlit run app.py
```

## O que acelera de fato

- `normer/rag/embeddings.py`: embeddings Hugging Face vão para GPU quando o PyTorch CUDA estiver ativo.
- `normer/rag/vectorstore.py`: o índice FAISS é persistido em CPU, mas o runtime tenta cloná-lo para GPU depois de carregar ou construir.

## Limitações

- O wheel `faiss-gpu-cu12` para pip em Linux é um pacote comunitário, não um wheel oficial publicado pelo projeto principal do FAISS.
- O runtime GPU do FAISS não é thread-safe por padrão; por isso o projeto serializa as chamadas de busca quando o índice sobe para GPU.
- Se o setup GPU falhar em qualquer ponto, o projeto continua funcional em CPU.
