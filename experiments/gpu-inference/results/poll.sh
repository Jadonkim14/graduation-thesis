while true; do
  echo "$(date +%T) $(curl -s http://127.0.0.1:9101/state | python3 -c "import sys,json; d=json.load(sys.stdin); print('on',d['nodes_on'],'boot',d['nodes_booting'],'drain',d['nodes_draining'],'busy',d['busy'],'q',d['queue_len'])")"
  sleep 5
done
