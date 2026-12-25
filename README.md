# Pré-requisitos

## 1. No computador
1. Instalar linux (qualquer versao do ubuntu/mint/debian serve)
2. Instalar compilador para android (correr estes comandos no terminal)
  - `wget https://dl.google.com/android/repository/android-ndk-r30-linux.zip`
  - `unzip android-ndk-*-linux.zip`
  - `mkdir /opt/android-ndk`
  - `sudo mv android-ndk-r*/ /opt/android-ndk`
  - `echo 'export ANDROID_NDK_HOME=/opt/android-ndk' >> ~/.bashrc`

## 2. Nos telemoveis
1. Instalar termux      
2. Dentro do termux correr o seguinte
  - `pkg install openssh`
  - `passwd` definir uma password (para ser usada para o login por ssh)
  - `sshd` comecar o servico de ssh
  - `whoami` guardar o user (u0_axxx)
  - `termux-wake-lock` evitar otimizacao da bateria
## 3. Novamente no computador
1. Configurar ssh
  - `ssh-keygen -t ed25519` (só é necessário correr uma vez!)
  - `nano~/.ssh/config` (acrescentar estas linhas para cada novo telemovel)
    - ```
      Host tlm1
        Hostname <ip do telemovel (ver nas def. wifi)>    
        User u0_axxx 
        Port 8022
      ```
  - `sudo ssh-copy-id tlm1`  

# Como usar
1. Fazer download do repositorio
  - `git clone repo_url && cd repo_name`
2. Compilar o script: `make`
3. Enviar para todos os telemoveis: `./control.sh deploy`
4. Comecar as leituras: `./control.sh start`
5. Parar leituras: `./control.sh stop` 
6. Recuperar dados csv: `./control pull`
