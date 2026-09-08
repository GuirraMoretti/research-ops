# Addon: Overleaf

## O que faz

Sincroniza `WORKSPACE/latex/` com o remoto Overleaf via clones Git temporários,
mantendo o repositório raiz intacto.

## Ativação

Configure no `WORKSPACE/.env`:

```dotenv
OVERLEAF_ENABLED=true
```

E adicione o remoto Git:

```bash
git remote add overleaf https://git.overleaf.com/SEU_PROJETO
```

O addon é considerado **ativo** quando `OVERLEAF_ENABLED=true` está no `.env`
**e** o remoto `overleaf` está configurado. Ambos são obrigatórios. O `doctor`
verifica os dois e indica o que está faltando.

## Comandos afetados

```bash
python3 research.py overleaf status   # somente leitura
python3 research.py overleaf pull     # preview; --apply para aplicar
python3 research.py overleaf push     # preview; --apply para aplicar
```

## Paradas obrigatórias

- `pull` exige ausência de alterações pendentes dentro de `WORKSPACE/latex/`.
- `push` exige pull recente (≤ 24 h) e que o commit remoto não tenha mudado.
- Compilação LaTeX falha bloqueia pull e push.
- Nunca resolve conflitos automaticamente.
