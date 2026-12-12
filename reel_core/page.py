"""The website's single page, kept as a Python string so it works the same locally and on Vercel."""

INDEX_HTML = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Reel Quote Studio</title>
<style>
  :root { color-scheme: dark; }
  body { margin: 0; font-family: system-ui, sans-serif; background: #121218; color: #eee; }
  main { max-width: 760px; margin: 0 auto; padding: 32px 16px 64px; }
  h1 { margin: 0 0 4px; }
  .sub { color: #9a9aa8; margin: 0 0 24px; }
  form { display: flex; gap: 8px; }
  input { flex: 1; padding: 12px; border-radius: 8px; border: 1px solid #3a3a4a; background: #1c1c26; color: #eee; font-size: 16px; }
  button { padding: 12px 20px; border: 0; border-radius: 8px; background: #6c63ff; color: #fff; font-size: 16px; cursor: pointer; }
  #status { margin: 16px 0; color: #ffb4b4; min-height: 1.2em; }
  .card { display: flex; gap: 20px; flex-wrap: wrap; margin-top: 8px; }
  .poster { width: 200px; border-radius: 10px; }
  .info { flex: 1; min-width: 240px; }
  .info h2 { margin-top: 0; }
  .row { display: flex; gap: 8px; flex-wrap: wrap; margin-top: 12px; }
  .row img { width: 140px; border-radius: 6px; }
  footer { margin-top: 48px; font-size: 13px; color: #8a8a98; }
</style>
</head>
<body>
<main>
  <h1>Reel Quote Studio</h1>
  <p class="sub">Type a movie name to get started.</p>
  <form id="searchForm">
    <input id="titleInput" placeholder="For example: Cast Away" autocomplete="off">
    <button type="submit">Search</button>
  </form>
  <div id="statusEl"></div>
  <div id="resultEl"></div>
  <footer>This product uses the TMDB API but is not endorsed or certified by TMDB.</footer>
</main>
<script>
const formEl = document.getElementById("searchForm");
const inputEl = document.getElementById("titleInput");
const statusEl = document.getElementById("statusEl");
const resultEl = document.getElementById("resultEl");

function make(tag, text, cls) {
  const node = document.createElement(tag);
  if (text) node.textContent = text;
  if (cls) node.className = cls;
  return node;
}

function showMovie(m) {
  resultEl.textContent = "";
  const card = make("div", null, "card");
  if (m.poster) {
    const img = make("img", null, "poster");
    img.src = m.poster;
    img.alt = "Poster of " + m.title;
    card.appendChild(img);
  }
  const info = make("div", null, "info");
  info.appendChild(make("h2", m.title + " (" + m.year + ")"));
  info.appendChild(make("p", m.overview));
  const row = make("div", null, "row");
  m.backdrops.forEach(function (url) {
    const img = make("img");
    img.src = url;
    img.alt = "Scene from " + m.title;
    row.appendChild(img);
  });
  info.appendChild(row);
  card.appendChild(info);
  resultEl.appendChild(card);
}

formEl.addEventListener("submit", async function (event) {
  event.preventDefault();
  const title = inputEl.value.trim();
  if (!title) return;
  statusEl.textContent = "Searching…";
  resultEl.textContent = "";
  try {
    const res = await fetch("/api/movie?title=" + encodeURIComponent(title));
    const data = await res.json();
    if (!res.ok) {
      statusEl.textContent = data.detail || "Something went wrong.";
      return;
    }
    statusEl.textContent = "";
    showMovie(data);
  } catch (err) {
    statusEl.textContent = "Could not reach the server.";
  }
});
</script>
</body>
</html>
"""
