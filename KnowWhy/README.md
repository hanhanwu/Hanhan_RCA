# KnownWhy


```sh
cd KnowWhy
npm run dev -- --host 127.0.0.1
```

Kill any running processes:

```sh
lsof -tiTCP:5173 -sTCP:LISTEN | xargs kill -9
```


```sh
cd KnowWhy
npm run demo -- --host 127.0.0.1
```

```sh
npm run reset

npm run cleanup
```