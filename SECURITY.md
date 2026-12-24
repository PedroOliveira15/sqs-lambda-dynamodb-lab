# Security boundaries

The local checks use an isolated Docker network and a synthetic table with dummy local SDK credentials. The [builder](Dockerfile) verifies hashes for the pinned Python wheels. The [ZIP](https://docs.aws.amazon.com/lambda/latest/dg/python-package.html) contains the handler and its dependencies. The test runner executes as a non-root user with a read-only root filesystem.

Each JSON body is limited to 4 KiB. IDs accept 1–64 ASCII letters, digits, underscores or hyphens. The handler rejects ambiguous JSON and validates the measurement range. A failed conditional write can return a previous item. Logs record only the exception class. Keep production data, credentials, state, plans, logs and generated packages out of Git.

The Terraform tests use a mock provider. Polling is disabled in the configuration. A live deployment requires a separate review of IAM, account allowlisting, load limits, retention, alerting and access to failed records. Use synthetic data when testing changes.

## Segurança

Os testes usam uma rede Docker interna e credenciais fictícias válidas apenas para o DynamoDB Local. A construção verifica os hashes das dependências Python. O executor roda sem privilégios de root e com o sistema de arquivos raiz em modo de leitura.

O limite por mensagem é 4 KiB. A função valida identificadores e valores, rejeita chaves duplicadas e registra apenas a classe do erro. Mantenha credenciais, dados reais, estado do Terraform, planos, logs e pacotes gerados fora do Git.

O consumo da fila começa desativado. Antes de qualquer implantação real, revise permissões, conta de destino, limites de processamento, retenção, alertas e acesso às mensagens com falha.
