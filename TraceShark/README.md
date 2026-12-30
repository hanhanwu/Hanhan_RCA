# TraceShark

Run these commands from the repository root, then open the local URL shown in the terminal.

```sh
cd TraceShark
npm run dev -- --host 127.0.0.1
```

Kill any running processes:

```sh
lsof -tiTCP:5173 -sTCP:LISTEN | xargs kill -9
```
