export BIN=/tmp/metro-bin AWS_ACCESS_KEY_ID=labkey AWS_SECRET_ACCESS_KEY=labsecret AWS_REGION=us-east-1 AWS_ALLOW_HTTP=true NO_PROXY=127.0.0.1,localhost no_proxy=127.0.0.1,localhost
store(){ d=$1; port=$2; mkdir -p $d/b/lab; $BIN/rclone-new serve s3 $d/b --addr 127.0.0.1:$port --auth-key labkey,labsecret >$d/rclone.log 2>&1 & echo $!; }
lite(){ port=$1; s3=$2; shift 2; AWS_ENDPOINT_URL_S3=http://127.0.0.1:$s3 $BIN/s2 lite --bind-address 127.0.0.1 --port $port "$@" >/tmp/claude-1000/lite-$port.log 2>&1 & echo $!; }
up(){ for i in $(seq 1 80); do curl -fsS http://127.0.0.1:$1/v1/basins >/dev/null 2>&1 && return 0; sleep .25; done; return 1; }
