
#!/usr/bin/env bash

PHONES=(samsung_a16 tlm1 tlm2 tlm_tio)
REMOTE_DIR="projects/accelerometer"

case "$1" in
    deploy)
        for phone in "${PHONES[@]}"; do
            (
                ssh "$phone" "mkdir -p ~/$REMOTE_DIR" &&
                scp accelerometer "$phone:~/$REMOTE_DIR/" &&
                ssh "$phone" "chmod +x ~/$REMOTE_DIR/accelerometer"
            ) &
        done
        wait
        ;;

    start)
        for phone in "${PHONES[@]}"; do
            (
                ssh -T -o BatchMode=yes -o ConnectTimeout=5 \
                    "$phone" "bash -s -- '$REMOTE_DIR'" <<'REMOTE'
cd "$HOME/$1" || exit 1

nohup ./accelerometer \
    --start-trim 10 \
    --end-trim 5 \
    > recording.log 2>&1 < /dev/null &

echo "Started PID: $!"
REMOTE
            ) &
        done
        wait
        ;;

     stop)
        for phone in "${PHONES[@]}"; do
            (
                echo "Stopping $phone..."
                ssh -n -T -o BatchMode=yes "$phone" '
                    pids=$(pgrep accelerometer)

                    if [ -z "$pids" ]; then
                        echo "No recorder running"
                        exit 0
                    fi

                    kill -TERM $pids
                '
            ) &
        done
        wait
        ;;

    pull)
        for phone in "${PHONES[@]}"; do
            mkdir -p "data/$phone"
            scp "$phone:~/$REMOTE_DIR/data/*.csv" \
                "data/$phone/" &
        done
        wait
        ;;

    status)
        for phone in "${PHONES[@]}"; do
            echo "=== $phone ==="
            ssh "$phone" "pgrep -a accelerometer"
        done
        ;;

    *)
        echo "Usage: $0 {deploy|start|stop|pull|status}"
        exit 1
        ;;
esac
