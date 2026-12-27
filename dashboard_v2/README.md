# Owner dashboard

React app for the owner: profile, documents, answers and widget.

```bash
npm install
npm run dev     # http://localhost:5174, with the API on port 8010
npm test
npm run build
```

## Layout

```text
src/
  main.tsx, styles.css   entry point and Tailwind styles
  api/                   API calls used by more than one component
  components/Name/       a component, with its tests, API calls and child parts
  test/                  helpers shared by tests
```

A file used by one component lives in that component's folder. Move it up to
`api/` or its own folder once a second component needs it.
