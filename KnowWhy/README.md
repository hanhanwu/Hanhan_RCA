# KnownWhy

Launch live website:
```sh
cd KnowWhy
npm run dev -- --host 127.0.0.1
```

Kill any running processes:
```sh
lsof -tiTCP:5173 -sTCP:LISTEN | xargs kill -9
```

Launch demo website:
```sh
cd KnowWhy
npm run demo -- --host 127.0.0.1
```

Reset live data:
```sh
npm run reset
```

Clean up docker:
```sh
npm run cleanup
```