# SQS Lambda DynamoDB Lab

[English](README.md) · **Português (Brasil)**

[![SQS Lambda CI](https://github.com/PedroOliveira15/sqs-lambda-dynamodb-lab/actions/workflows/verify.yml/badge.svg?branch=main&event=push)](https://github.com/PedroOliveira15/sqs-lambda-dynamodb-lab/actions/workflows/verify.yml)

Um lote de leituras de rede pode conter registros válidos, reenvios e dados conflitantes. Esta **Lambda em Python 3.12** devolve os identificadores das mensagens SQS que precisam de outra tentativa. Ela usa uma chave de negócio separada para impedir que uma repetição sobrescreva a leitura no DynamoDB.

**Resultado local** · Seis entregas simultâneas da mesma leitura passaram e deixaram um item no DynamoDB Local. Em um lote misto, duas leituras válidas foram salvas e apenas a entrega inválida voltou para nova tentativa.

[Função](handler.py) · [Testes de integração](test_handler.py) · [Evidências](docs/verification.md) · [Limites de segurança](SECURITY.md)

```mermaid
flowchart LR
    Q["SQS · fila padrão"] -->|Lote| L["Lambda · Python 3.12"]
    L -->|Escrita condicional| D["DynamoDB · eventId"]
    L -.->|IDs com falha| Q
    Q -->|Após 5 recebimentos| F["Fila de falhas"]
```

O diagrama mostra o que o Terraform descreve. A execução local chama a função empacotada com eventos SQS fictícios e usa um processo real do DynamoDB Local. A fila gerenciada e o ambiente da Lambda na AWS ficam fora do teste.

## 1. Baixe o projeto

[Baixe o ZIP](https://github.com/PedroOliveira15/sqs-lambda-dynamodb-lab/archive/refs/heads/main.zip), extraia o conteúdo e abra um terminal em `sqs-lambda-dynamodb-lab-main`. Para usar Git, execute estes comandos.

```sh
git clone https://github.com/PedroOliveira15/sqs-lambda-dynamodb-lab.git
cd sqs-lambda-dynamodb-lab
```

## 2. Gere o ZIP da Lambda e teste o pacote

Instale **Docker com contêineres Linux, BuildKit e Compose v2+** e **PowerShell 7.4+**. Inicie o Docker e abra o terminal na pasta do `Dockerfile`. Na primeira execução, o Docker baixa as imagens e as dependências Python. Não é necessário instalar Python na máquina nem configurar credenciais da AWS.

```sh
docker compose version
pwsh -NoProfile -NonInteractive -File ./scripts/verify.ps1
```

O [script](scripts/verify.ps1) gera `build/ingest.zip`, exibe o SHA-256 e cria uma rede Docker interna sem portas publicadas. O [executor dos testes](scripts/test_package.py) compara o código empacotado com o arquivo original, extrai o ZIP e confirma que a função, o boto3 e o botocore foram carregados do pacote. Ao terminar, o script remove os contêineres e dados temporários e mantém o ZIP local.

O resultado esperado é **9 testes**, `OK` e `PASS | packaged handler and SDK`. Os avisos de adiamento aparecem nos casos de erro induzido. Para gerar somente o ZIP, execute `pwsh -NoProfile -File ./scripts/verify.ps1 -PackageOnly`.

## 3. Verifique a infraestrutura

Instale o [Terraform](https://developer.hashicorp.com/terraform/install) 1.9 ou posterior da série 1.x. O CI usa 1.17.3. Gere o ZIP da etapa 2 antes de executar estes comandos na raiz do projeto. A inicialização baixa o provedor fixado no [arquivo de dependências](infra/.terraform.lock.hcl).

```sh
terraform -chdir=infra fmt -check -recursive
terraform -chdir=infra init -backend=false -input=false -lockfile=readonly
terraform -chdir=infra validate
terraform -chdir=infra test -no-color
```

Os [testes](infra/tests/safety.tftest.hcl) usam [um provedor AWS simulado](https://developer.hashicorp.com/terraform/language/tests/mocking) e executam apenas `plan`. Nenhuma credencial é necessária. O [CI](.github/workflows/verify.yml) tem permissão de leitura e roda em pushes e pull requests para `main` ou por acionamento manual. Não execute `terraform apply` para testar este projeto. A criação de recursos reais pode gerar custos.

O resultado esperado é **5 passed, 0 failed**. A [configuração](infra/ingest.tf) calcula o hash do ZIP, limita a permissão na tabela a `PutItem`, habilita a criptografia nas duas filas e deixa o consumo desativado. Os planos simulados verificam se apenas a fila de entrada pode encaminhar mensagens para a fila de falhas.

## 4. Entenda os dois identificadores

Cada registro do SQS tem um `messageId`. O JSON no campo `body` contém o identificador de negócio `eventId`.

```json
{"eventId":"evt-07","deviceId":"ont-07","latencyMs":325}
```

| Entrega | Leitura | Resultado |
| --- | --- | --- |
| `delivery-1` | `evt-07`, 325 ms | Grava `ONT-07` com o estado `DEGRADED`. |
| `delivery-2` | `evt-08`, −1 ms | Rejeita a medição e devolve o identificador do SQS. |
| `delivery-3` | `evt-07`, 325 ms | Reconhece a repetição sem sobrescrever o registro. |

A [resposta parcial do lote](https://docs.aws.amazon.com/lambda/latest/dg/services-sqs-errorhandling.html) indica a entrega que precisa de nova tentativa.

```json
{"batchItemFailures":[{"itemIdentifier":"delivery-2"}]}
```

Se outra entrega reutilizar `evt-07` com uma medição diferente, a escrita condicional preserva a leitura original e a função devolve a entrega conflitante. Quando restam menos de oito segundos de execução, a função adia os registros ainda pendentes. A fila foi configurada para encaminhar falhas persistentes à fila de falhas após cinco recebimentos. O comportamento gerenciado e as permissões IAM ainda exigem validação em nuvem.
