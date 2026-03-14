# Monitoramento de Nós Distribuídos via Sockets TCP

Aplicação distribuída em Python 3 (bibliotecas padrão) para registro e
monitoramento de nós em uma rede, utilizando comunicação TCP com sockets.

## Visão geral

O sistema possui dois componentes:

- **`servidor.py`** — Mantém o cadastro de nós, recebe heartbeats e responde
  consultas. Utiliza `selectors` para multiplexar conexões de forma
  eficiente em uma única thread de I/O, com uma thread auxiliar para
  expiração automática de nós inativos.

- **`cliente.py`** — Representa um nó da rede. Ao iniciar, conecta-se ao
  servidor, registra-se e passa a enviar heartbeats automáticos. Oferece
  um menu interativo para consultar nós ativos ou desconectar-se.

## Execução

```
# Terminal 1 — iniciar o servidor
python servidor.py            # porta padrão: 9090
python servidor.py 7777       # porta customizada

# Terminal 2 — primeiro nó
python cliente.py maquina1

# Terminal 3 — segundo nó
python cliente.py maquina2

# Com host/porta personalizados
python cliente.py maquina3 10.0.0.5 7777
```

## Protocolo

A comunicação usa **JSON** delimitado por quebra de linha (`\n`).

### Formato das requisições

```json
{"action": "register",    "node": "maquina1"}
{"action": "heartbeat",   "node": "maquina1"}
{"action": "list"}
{"action": "disconnect",  "node": "maquina1"}
```

### Formato das respostas

```json
{"status": "ok",   "msg": "Nó 'maquina1' registrado com sucesso"}
{"status": "ok",   "msg": "heartbeat recebido"}
{"status": "ok",   "nos_ativos": ["maquina1", "maquina2"], "total": 2}
{"status": "ok",   "msg": "Nó 'maquina1' desconectado"}
{"status": "erro", "msg": "Ação desconhecida: 'xyz'"}
```

## Detalhes técnicos

| Aspecto | Implementação |
|---|---|
| **Concorrência no servidor** | `selectors.DefaultSelector` (multiplexação de I/O baseada em eventos) |
| **Serialização** | `json` da biblioteca padrão |
| **Heartbeat automático** | Thread daemon no cliente, intervalo de 3 segundos |
| **Expiração** | Thread daemon no servidor remove nós sem heartbeat há mais de 10 segundos |
| **Thread-safety** | `threading.Lock` protege o dicionário de nós |
| **Fragmentação TCP** | Buffer acumula bytes até encontrar delimitador `\n` |
| **Falhas de conexão** | Capturadas sem derrubar o servidor; nó expira naturalmente |
| **Bibliotecas externas** | Nenhuma — apenas `socket`, `selectors`, `json`, `threading`, `time`, `sys` |

## Diferenças em relação a uma abordagem com threads por cliente

A escolha de `selectors` ao invés de criar uma thread por conexão traz
vantagens em escalabilidade: uma única thread de I/O gerencia todas as
conexões via polling de eventos, consumindo menos recursos do sistema
operacional. A thread separada existe apenas para a tarefa periódica
de limpar nós expirados.