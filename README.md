# Gravar movimentos com telemóveis Android

Este projeto usa o acelerómetro de um ou vários telemóveis para medir movimentos. A partir de um computador Linux, pode iniciar e parar as gravações, copiar os resultados e ver os movimentos num gráfico.

**Para o primeiro teste, reserve 30 segundos.** O programa elimina os primeiros 10 segundos e os últimos 5. Se começar a gravar, esperar 12 segundos, mover o telemóvel durante 10 segundos e esperar mais 8 antes de parar, deverá obter cerca de 15 segundos de dados.

- [Preparar o equipamento](#preparar-o-equipamento)
- [Gravar com um telemóvel](#gravar-com-um-telemóvel)
- [Gravar com vários telemóveis](#gravar-com-vários-telemóveis)
- [Ver e comparar os resultados](#ver-e-comparar-os-resultados)
- [Resolver problemas](#resolver-problemas)

## Preparar o equipamento

Faça esta configuração uma vez. Os exemplos usam um computador Linux de 64 bits com processador Intel ou AMD, Ubuntu, Mint ou Debian, e um telemóvel Android com acelerómetro. A configuração de origem destina-se a Android 15 (API 35) e ARM de 64 bits.

Ligue o computador e os telemóveis à mesma rede Wi-Fi de confiança. Execute os comandos no **terminal do computador**, exceto quando a indicação for **Termux**. Copie uma linha de cada vez e carregue em Enter.

### 1. Obter o projeto no computador

```bash
sudo apt update
sudo apt install git make wget unzip openssh-client nano python3-venv
```

Se já tem o projeto, abra a pasta que contém este README no gestor de ficheiros e escolha **Abrir no terminal**. Caso contrário, descarregue-o e entre na pasta com estes comandos.

```bash
git clone https://github.com/suetam-otnip/aclm.git
cd aclm
```

### 2. Preparar o programa para Android

O Android NDK é a ferramenta que transforma o código num programa para o telemóvel. Se já estiver instalado em `/opt/android-ndk`, passe diretamente ao comando `make`.

```bash
wget https://dl.google.com/android/repository/android-ndk-r30-linux.zip
unzip android-ndk-r30-linux.zip
sudo mv android-ndk-r30 /opt/android-ndk
```

Na pasta do projeto, execute o seguinte comando.

```bash
make
```

Confirme que apareceu um ficheiro chamado `accelerometer`. É este ficheiro que vai enviar para o telemóvel.

### 3. Preparar cada telemóvel

Instale o [Termux](https://termux.dev/), uma aplicação que permite escrever comandos no Android. Abra o **Termux** e execute as linhas seguintes. Quando chegar a `passwd`, escolha uma palavra-passe e escreva-a duas vezes. É normal não aparecer nada enquanto escreve.

```bash
pkg install openssh procps
passwd
whoami
sshd
termux-wake-lock
```

Anote o nome que apareceu após `whoami` (por exemplo, `u0_a123`). Nas definições de Wi-Fi, abra os detalhes da rede ligada e anote o endereço IPv4 do telemóvel (por exemplo, `192.168.1.42`).

O comando `sshd` permite a ligação a partir do computador. O comando `termux-wake-lock` ajuda a manter o telemóvel ativo. Volte a executar ambos se reiniciar o telemóvel.

### 4. Ligar o computador ao telemóvel

No computador, crie uma chave para poder ligar-se sem escrever a palavra-passe do telemóvel a cada comando. Se já tiver uma chave SSH, reutilize-a. **Não substitua uma chave existente.**

```bash
ssh-keygen -t ed25519
```

Carregue em Enter para aceitar a localização sugerida. Se proteger a chave com uma frase-passe, use `ssh-add ~/.ssh/id_ed25519` para a desbloquear antes de usar o controlo em grupo.

Abra o ficheiro de ligações no computador.

```bash
nano ~/.ssh/config
```

Acrescente este bloco no fim. Mantenha o nome curto `tlm1` para seguir o exemplo e substitua o endereço e o utilizador pelos que anotou.

```text
Host tlm1
    HostName 192.168.1.42
    User u0_a123
    Port 8022
```

Guarde com **Ctrl+O**, confirme com **Enter** e saia com **Ctrl+X**. Copie a chave e teste a ligação.

```bash
ssh-copy-id tlm1
ssh -o BatchMode=yes tlm1 whoami
```

Na primeira ligação, confirme que o endereço é o do telemóvel antes de aceitar com `yes`. Introduza a palavra-passe definida no Termux quando solicitado. O segundo comando deve mostrar o utilizador do Termux sem pedir a palavra-passe.

## Gravar com um telemóvel

Na pasta do projeto, envie o programa uma vez. Repita este envio se voltar a compilar uma versão diferente.

```bash
ssh tlm1 'mkdir -p ~/projects/accelerometer'
scp accelerometer tlm1:projects/accelerometer/
ssh tlm1 'chmod +x ~/projects/accelerometer/accelerometer'
```

Para cada gravação, execute o comando seguinte e mantenha o terminal aberto.

```bash
ssh -t tlm1 'cd ~/projects/accelerometer && ./accelerometer'
```

Quando aparecer `Recording to:`, faça o teste de 30 segundos descrito no início. Prima **Ctrl+C** para parar. Confirme que `Saved samples` indica um número superior a zero.

Copie as gravações para o computador e veja a lista, com os ficheiros mais recentes primeiro.

```bash
mkdir -p data/tlm1
scp 'tlm1:projects/accelerometer/data/*.csv' data/tlm1/
ls -lt data/tlm1/
```

Pode agora [abrir o gráfico](#ver-e-comparar-os-resultados).

## Gravar com vários telemóveis

O ficheiro `control.sh` tenta contactar **todos** os nomes da lista `PHONES`. A lista original contém `samsung_a16`, `tlm1`, `tlm2` e `tlm_tio`. Configure uma ligação por telemóvel como nos passos 3 e 4, com nomes distintos. Se usar apenas dois, por exemplo, abra `nano control.sh` e ajuste a linha da lista para `PHONES=(tlm1 tlm2)`. Guarde com **Ctrl+O**, **Enter** e **Ctrl+X**.

Execute cada comando no computador, na ordem indicada. Espere pelo fim de cada comando antes de avançar.

| Comando | Quando usar |
| --- | --- |
| `./control.sh deploy` | Para enviar o programa após a compilação ou ao adicionar um telemóvel. |
| `./control.sh start` | Uma vez no início de cada sessão. A gravação continua em segundo plano. |
| `./control.sh status` | Confirme que aparece um processo `accelerometer` por telemóvel. |
| `./control.sh stop` | Pelo menos 5 segundos depois do último movimento que quer guardar. |
| `./control.sh status` | Confirme que já não aparecem processos antes de copiar os dados. |
| `./control.sh pull` | Para copiar todos os CSV para `data/`, numa pasta por telemóvel. |

Para alinhar as gravações mais tarde, espere pelo menos 10 segundos após o arranque de todos os aparelhos. Depois, faça um movimento curto e distinto que todos sintam, por exemplo, movendo o suporte comum. O arranque em grupo pode ter pequenas diferenças de tempo.

## Ver e comparar os resultados

Cada ficheiro CSV é uma tabela. O nome inclui a data e a hora de início no telemóvel. A coluna `timestamp_ns` indica o tempo do sensor em nanossegundos. As colunas `x`, `y` e `z` mostram a aceleração em três direções, em m/s², incluindo a gravidade. Por isso, mesmo em repouso, é normal ver valores diferentes de zero.

No computador, prepare as ferramentas de análise uma vez, na pasta do projeto.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install numpy pandas scipy matplotlib PyQt6
```

**Substitua os nomes de exemplo pelos ficheiros que copiou.** Pode escrever o início do nome e premir **Tab** para o completar.

### Ver uma gravação

```bash
.venv/bin/python viewer.py data/tlm1/suspension_20261225_014410.csv
```

Prima **Espaço** para iniciar ou pausar e use as setas esquerda e direita para saltar 5 segundos. Arraste **Time** para escolher o instante e **Window** para alterar quantos segundos aparecem no gráfico. Feche a janela para voltar ao terminal.

### Comparar duas gravações

```bash
.venv/bin/python compare.py data/tlm1/suspension_20261225_014410.csv data/tlm2/suspension_20261225_014410.csv
```

Escolha **magnitude** para ver a intensidade total da aceleração ou selecione um eixo. Arraste o controlo de tempo para sobrepor os picos. **Print offsets** mostra os ajustes no terminal. Estes ajustes visuais não alteram os ficheiros.

### Guardar cópias alinhadas

Identifique no gráfico um intervalo que inclua o mesmo movimento em ambas as gravações. Conte os segundos desde o início dos dados guardados, já depois do corte inicial. Se o movimento aparecer entre os segundos 3 e 7, use o exemplo seguinte.

```bash
.venv/bin/python synchronize.py --interval 3 7 --plot data/tlm1/suspension_20261225_014410.csv data/tlm2/suspension_20261225_014410.csv
```

O primeiro ficheiro serve de referência. Compare os gráficos **Before** e **After** e feche a janela para continuar. Se a correspondência for suficientemente clara, o programa guarda cópias com o sufixo `_synched.csv` junto dos originais. As cópias cobrem toda a duração comum, com 200 leituras por segundo por defeito. Se aparecer `weak or ambiguous match`, escolha um intervalo com um movimento mais distinto.

## Resolver problemas

| O que acontece | O que verificar |
| --- | --- |
| A ligação falha ou demora demasiado | Confirme a rede Wi-Fi, o endereço atual em `~/.ssh/config` e execute `sshd` no Termux. Repita o teste com `ssh -o BatchMode=yes tlm1 whoami`. |
| O ficheiro só tem a primeira linha | Repita o teste de 30 segundos. Uma gravação de 15 segundos ou menos pode ficar sem dados após os cortes. |
| O grupo arrancou, mas falta uma gravação | Consulte o registo com `ssh tlm1 'cat ~/projects/accelerometer/recording.log'`, substituindo `tlm1` pelo nome do aparelho em falta. Faça-o antes de voltar a iniciar, pois o registo é substituído. |
| O gráfico não encontra o ficheiro | Execute `ls data/tlm1/` e confirme o nome completo, incluindo a extensão `.csv`. |

Quando terminar, execute `termux-wake-unlock` no Termux de cada telemóvel para voltar a permitir a suspensão e poupar bateria.
