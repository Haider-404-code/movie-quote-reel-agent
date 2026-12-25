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
  button:disabled { opacity: 0.5; cursor: default; }
  button.secondary { background: #2a2a38; }
  #statusEl { margin: 16px 0; color: #ffb4b4; min-height: 1.2em; }
  .card { display: flex; gap: 20px; flex-wrap: wrap; margin-top: 8px; }
  .poster { width: 200px; border-radius: 10px; }
  .info { flex: 1; min-width: 240px; }
  .info h2 { margin-top: 0; }
  .row { display: flex; gap: 8px; flex-wrap: wrap; margin: 12px 0; }
  .row img { width: 140px; border-radius: 6px; }
  h3 { margin: 32px 0 8px; }
  .note { color: #9a9aa8; font-size: 14px; margin: 4px 0 12px; }
  .quote { background: #1c1c26; border: 2px solid transparent; border-radius: 12px; padding: 16px; margin: 12px 0; }
  .quote.selected { border-color: #6c63ff; }
  .quote blockquote { margin: 0 0 8px; font-size: 20px; line-height: 1.4; }
  .who { color: #9a9aa8; font-size: 14px; margin-bottom: 8px; }
  .badge { display: inline-block; padding: 2px 10px; border-radius: 999px; font-size: 13px; font-weight: 600; margin-right: 6px; }
  .Verified { background: #1f5130; color: #9af0b4; }
  .Likely { background: #5a4a14; color: #ffe08a; }
  .Unverified { background: #5a2020; color: #ffb4b4; }
  .doubt { background: #4a2a14; color: #ffc999; }
  .why, .hook { font-size: 14px; margin: 8px 0 0; }
  .hook { color: #b9b4ff; }
  .quote button { margin-top: 12px; padding: 8px 16px; font-size: 14px; }
  textarea { width: 100%; box-sizing: border-box; min-height: 120px; padding: 12px; border-radius: 8px; border: 1px solid #3a3a4a; background: #1c1c26; color: #eee; font-size: 15px; }
  select { background: #1c1c26; color: #eee; border: 1px solid #3a3a4a; border-radius: 6px; padding: 4px 8px; }
  .musicopt { display: block; margin: 8px 0 12px; font-size: 14px; color: #c8c8d4; }
  .reelbox { margin: 12px 0; }
  .reelbox video { width: 320px; max-width: 100%; border-radius: 12px; display: block; margin-bottom: 8px; }
  .reelbox a { display: inline-block; padding: 10px 18px; border-radius: 8px; background: #6c63ff; color: #fff; text-decoration: none; }
  .grid { display: flex; flex-wrap: wrap; gap: 10px; }
  .tile { width: 130px; font-size: 13px; text-align: center; }
  .tile img { width: 100%; height: 190px; object-fit: cover; border-radius: 8px; border: 3px solid transparent; box-sizing: border-box; cursor: pointer; }
  .tile img.picked { border-color: #6c63ff; }
  .tile a { color: #b9b4ff; display: block; }
  .suggest button { display: flex; align-items: center; gap: 12px; width: 100%; margin-top: 4px; padding: 8px; background: #1c1c26; text-align: left; }
  .suggest img, .suggest span.blank { width: 40px; height: 60px; border-radius: 4px; }
  .steps { display: flex; gap: 6px; margin-bottom: 16px; }
  .steps button { flex: 1; padding: 10px 4px; font-size: 14px; background: #2a2a38; }
  .steps button.current { background: #6c63ff; font-weight: 700; }
  [hidden] { display: none !important; }
  .msg, #statusEl:not(:empty) { font-weight: 700; font-size: 16px; color: #ffe08a; background: #33290f; border-left: 5px solid #ffc933; border-radius: 6px; padding: 12px 14px; }
  .next { display: block; margin-top: 24px; }
  .choice { display: block; margin: 6px 0; font-size: 15px; color: #b9b4ff; cursor: pointer; }
  .choice input { flex: none; margin-right: 8px; }
  .own input { display: block; width: 100%; box-sizing: border-box; margin: 8px 0; }
  footer { margin-top: 48px; font-size: 13px; color: #8a8a98; }
  footer p { margin: 4px 0; }
</style>
</head>
<body>
<main>
  <h1>Reel Quote Studio</h1>
  <p class="sub">Type a movie name to find a relatable quote for a reel.</p>
  <nav id="stepsEl" class="steps"></nav>
  <div id="statusEl"></div>
  <section id="step1">
  <form id="searchForm">
    <input id="titleInput" placeholder="For example: Cast Away" autocomplete="off">
    <button type="submit">Search</button>
  </form>
  <div id="suggestEl" class="suggest"></div>
  <div id="resultEl"></div>
  </section>
  <section id="step2" hidden><div id="quotesEl"></div></section>
  <section id="step3" hidden><div id="picturesEl"></div></section>
  <section id="step4" hidden><div id="reelEl"></div></section>
  <footer>
    <p>This product uses the TMDB API but is not endorsed or certified by TMDB.</p>
    <p>Quote checks use text from Wikiquote, available under CC BY-SA.</p>
    <p>Quotes are suggested by AI and matched against Wikiquote. Always confirm a quote before you post it.</p>
  </footer>
</main>
<script>
const formEl = document.getElementById("searchForm");
const inputEl = document.getElementById("titleInput");
const statusEl = document.getElementById("statusEl");
const resultEl = document.getElementById("resultEl");
const quotesEl = document.getElementById("quotesEl");

let currentMovie = null;
let selectedOption = null;
let lastVideoUrl = null;
let captionBox = null;
let currentCredit = "";
let chosenImages = [];

const picturesEl = document.getElementById("picturesEl");
const reelEl = document.getElementById("reelEl");
const stepNames = ["1. Movie", "2. Quote", "3. Pictures", "4. Reel"];
let unlocked = 1;

const stepButtons = stepNames.map(function (name, i) {
  const button = document.createElement("button");
  button.type = "button";
  button.textContent = name;
  button.addEventListener("click", function () { showStep(i + 1); });
  document.getElementById("stepsEl").appendChild(button);
  return button;
});

function showStep(number) {
  stepButtons.forEach(function (button, i) {
    document.getElementById("step" + (i + 1)).hidden = i + 1 !== number;
    button.className = i + 1 === number ? "current" : "";
    button.disabled = i + 1 > unlocked;
  });
  statusEl.textContent = "";
  window.scrollTo(0, 0);
}

function resetSteps() {
  unlocked = 1;
  quotesEl.textContent = "";
  picturesEl.textContent = "";
  reelEl.textContent = "";
  showStep(1);
}

function nextButton(text, step) {
  const button = make("button", text, "next");
  button.addEventListener("click", function () { showStep(step); });
  return button;
}

function make(tag, text, cls) {
  const node = document.createElement(tag);
  if (text) node.textContent = text;
  if (cls) node.className = cls;
  return node;
}

function showMovie(m) {
  currentMovie = m;
  selectedOption = null;
  resetSteps();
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
  const findBtn = make("button", "Find quotes");
  findBtn.addEventListener("click", function () { findQuotes(findBtn); });
  info.appendChild(findBtn);
  const ownBtn = make("button", "Write my own quote", "secondary");
  ownBtn.style.marginLeft = "8px";
  ownBtn.addEventListener("click", function () {
    showQuotes({ movie: { title: m.title }, wikiquote: { found: false }, options: [],
                 caption: m.title + " (" + m.year + ")", hashtags: ["#movies", "#moviequotes", "#reels"] });
    unlocked = 2;
    showStep(2);
  });
  info.appendChild(ownBtn);
  card.appendChild(info);
  resultEl.appendChild(card);
}

async function findQuotes(button) {
  button.disabled = true;
  quotesEl.textContent = "";
  statusEl.textContent = "Finding and checking quotes. This can take up to 30 seconds…";
  let url = "/api/quotes?title=" + encodeURIComponent(currentMovie.title) + "&movie_id=" + currentMovie.id;
  if (/^[0-9]{4}$/.test(currentMovie.year)) url += "&year=" + currentMovie.year;
  try {
    const res = await fetch(url);
    const data = await res.json();
    if (!res.ok) {
      statusEl.textContent = data.detail || "Something went wrong.";
    } else {
      statusEl.textContent = "";
      showQuotes(data);
      unlocked = 2;
      showStep(2);
    }
  } catch (err) {
    statusEl.textContent = "Could not reach the server.";
  }
  button.disabled = false;
}

function setCaptionCredit(credit) {
  // Keep exactly one music credit in the caption: remove the previous one, then add the new one.
  if (!captionBox) return;
  if (currentCredit) {
    captionBox.value = captionBox.value.replace("\\n\\n" + currentCredit, "").replace(currentCredit, "");
  }
  currentCredit = credit || "";
  if (currentCredit) captionBox.value = captionBox.value + "\\n\\n" + currentCredit;
}

async function showPicker(box) {
  const movieId = currentMovie.id;
  box.textContent = "Loading pictures…";
  try {
    const res = await fetch("/api/images?movie_id=" + movieId);
    if (!res.ok) throw new Error();
    const data = await res.json();
    box.textContent = "";
    box.appendChild(make("p", "Click up to 2 pictures for the reel: the first is the opening, the second sits behind the quote. Skip this to choose automatically.", "msg"));
    const tiles = [];
    function refresh() {
      tiles.forEach(function (t) {
        const n = chosenImages.indexOf(t.path);
        t.img.className = n < 0 ? "" : "picked";
        t.label.textContent = n < 0 ? "" : (n === 0 ? "1: opening" : "2: quote");
      });
    }
    [["Posters", data.posters], ["Scenes", data.scenes]].forEach(function (group) {
      box.appendChild(make("h4", group[0]));
      const grid = make("div", null, "grid");
      group[1].forEach(function (path) {
        const tile = make("div", null, "tile");
        const img = make("img");
        img.src = "https://image.tmdb.org/t/p/w342" + path;
        img.alt = group[0] + " picture";
        const label = make("div");
        const link = make("a", "Download cover");
        link.href = "/api/cover?movie_id=" + movieId + "&path=" + encodeURIComponent(path);
        link.download = "reel-cover.jpg";
        img.addEventListener("click", function () {
          const n = chosenImages.indexOf(path);
          if (n >= 0) chosenImages.splice(n, 1);
          else if (chosenImages.length < 2) chosenImages.push(path);
          refresh();
        });
        tile.appendChild(img);
        tile.appendChild(label);
        tile.appendChild(link);
        grid.appendChild(tile);
        tiles.push({ path: path, img: img, label: label });
      });
      box.appendChild(grid);
    });
  } catch (err) {
    box.textContent = "Could not load pictures. The reel will choose them automatically.";
  }
}

async function makeReel(button, box, withMusic, moodSelect) {
  const manualMood = moodSelect.value && moodSelect.value !== "auto";
  if (!selectedOption) return;
  button.disabled = true;
  box.textContent = "";
  statusEl.textContent = "Building your reel. This can take up to a minute\u2026";
  try {
    const res = await fetch("/api/reel", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        movie_id: currentMovie.id,
        quote: selectedOption.quote,
        character: (selectedOption.character || "").slice(0, 60),
        hook: (selectedOption.hook || "").slice(0, 80),
        mood: manualMood ? moodSelect.value : (selectedOption.mood || "relatable"),
        music_terms: manualMood ? [] : (selectedOption.music_terms || []),
        strict_mood: Boolean(manualMood),
        with_music: withMusic,
        images: chosenImages
      })
    });
    if (!res.ok) {
      let message = "Could not build the reel.";
      try {
        const err = await res.json();
        if (typeof err.detail === "string") message = err.detail;
      } catch (e) {}
      statusEl.textContent = message;
    } else {
      const blob = await res.blob();
      if (lastVideoUrl) URL.revokeObjectURL(lastVideoUrl);
      lastVideoUrl = URL.createObjectURL(blob);
      const video = make("video");
      video.src = lastVideoUrl;
      video.controls = true;
      video.loop = true;
      video.playsInline = true;
      box.appendChild(video);
      const link = make("a", "Download reel");
      link.href = lastVideoUrl;
      link.download = "reel.mp4";
      box.appendChild(link);
      const creditHeader = res.headers.get("X-Music-Credit");
      const credit = creditHeader ? decodeURIComponent(creditHeader) : "";
      setCaptionCredit(credit);
      if (credit) {
        box.appendChild(make("p", credit, "note"));
        box.appendChild(make("p", "The music credit was added to your caption below. Keep it when you post.", "msg"));
      } else if (withMusic) {
        const why = res.headers.get("X-Music-Status");
        let text = "No suitable free music was found this time, so the reel is silent. Click Make reel again to try another track, or add a track in Instagram.";
        if (why === "rate_limited") text = "The free music service is busy (it limits how fast we can ask). Wait a minute, then click Make reel again. Or add a track in Instagram.";
        if (why === "error") text = "The free music service had a problem, so the reel is silent. Click Make reel again to retry.";
        box.appendChild(make("p", text, "msg"));
      } else {
        box.appendChild(make("p", "This reel has no music. Add a track in Instagram when you post.", "msg"));
      }
      statusEl.textContent = "";
    }
  } catch (err) {
    statusEl.textContent = "Could not reach the server.";
  }
  button.disabled = false;
}

function wikiLink(page) {
  const link = make("a", page);
  link.href = "https://en.wikiquote.org/wiki/" + encodeURIComponent(page.replace(/ /g, "_"));
  link.target = "_blank";
  link.rel = "noopener";
  link.style.color = "#b9b4ff";
  return link;
}

function showQuotes(data) {
  quotesEl.textContent = "";
  picturesEl.textContent = "";
  reelEl.textContent = "";
  const toPictures = nextButton("Next: choose pictures", 3);
  toPictures.disabled = true;
  quotesEl.appendChild(make("h3", "Quote options"));
  const note = make("p", null, "note");
  if (!data.options.length) {
    note.textContent = "Write your own quote below.";
  } else if (data.wikiquote.found) {
    note.appendChild(document.createTextNode("Checked against the Wikiquote page "));
    note.appendChild(wikiLink(data.wikiquote.page));
    note.appendChild(document.createTextNode(". Verified means the line was found there."));
  } else {
    note.textContent = "No Wikiquote page was found for this movie, so these quotes could not be checked.";
  }
  quotesEl.appendChild(note);

  const reelBtn = make("button", "Make reel");
  const musicLabel = make("label", null, "musicopt");
  const musicCheck = make("input");
  musicCheck.type = "checkbox";
  musicCheck.checked = true;
  musicLabel.appendChild(musicCheck);
  musicLabel.appendChild(document.createTextNode(" Add free background music (the credit is added to your caption)"));
  const moodLabel = make("label", null, "musicopt");
  moodLabel.appendChild(document.createTextNode("Music mood: "));
  const moodSelect = make("select");
  [["auto", "Auto (matches the quote)"], ["sad", "Sad"], ["heartbreak", "Heartbreak"], ["funny", "Funny"],
   ["relatable", "Chill"], ["hope", "Hopeful"], ["mystery", "Mystery"], ["rock", "Rock"]].forEach(function (pair) {
    const option = make("option", pair[1]);
    option.value = pair[0];
    moodSelect.appendChild(option);
  });
  moodLabel.appendChild(moodSelect);
  reelBtn.disabled = true;
  const reelBox = make("div", null, "reelbox");
  reelBtn.addEventListener("click", function () { makeReel(reelBtn, reelBox, musicCheck.checked, moodSelect); });

  const cards = [];
  function select(option, node, button, doneText) {
    selectedOption = option;
    cards.forEach(function (c) {
      c.node.classList.remove("selected");
      c.button.textContent = c.text;
    });
    node.classList.add("selected");
    button.textContent = doneText;
    reelBtn.disabled = false;
    reelBox.textContent = "";
    setCaptionCredit("");
    toPictures.disabled = false;
    unlocked = 4;
    stepButtons.forEach(function (b) { b.disabled = false; });   // no jump to the top
  }
  data.options.forEach(function (o) {
    const card = make("div", null, "quote");
    card.appendChild(make("blockquote", "\\u201c" + o.quote + "\\u201d"));
    card.appendChild(make("div", o.character + " \\u2022 " + data.movie.title, "who"));
    const badges = make("div");
    badges.appendChild(make("span", o.label, "badge " + o.label));
    if (o.ai_doubt) badges.appendChild(make("span", "AI doubts the exact wording", "badge doubt"));
    card.appendChild(badges);
    if (o.why) card.appendChild(make("p", o.why, "why"));
    const choices = (o.hooks || []).concat([""]);
    o.hook = choices[0];
    choices.forEach(function (text) {
      const label = make("label", null, "choice");
      const radio = make("input");
      radio.type = "radio";
      radio.name = "hook" + cards.length;
      radio.checked = text === o.hook;
      radio.addEventListener("change", function () {
        o.hook = text;
        if (selectedOption === o) reelBox.textContent = "";
      });
      label.appendChild(radio);
      label.appendChild(document.createTextNode(text || "No hook line"));
      card.appendChild(label);
    });
    if (o.music_terms && o.music_terms.length) card.appendChild(make("p", "Music style: " + o.music_terms.join(", "), "hook"));
    const choose = make("button", "Use this quote", "secondary");
    choose.addEventListener("click", function () { select(o, card, choose, "Selected"); });
    card.appendChild(choose);
    cards.push({ node: card, button: choose, text: "Use this quote" });
    quotesEl.appendChild(card);
  });

  const own = make("div", null, "quote own");
  own.appendChild(make("h3", "Your own quote"));
  function field(placeholder, max) {
    const input = make("input");
    input.placeholder = placeholder;
    input.maxLength = max;
    own.appendChild(input);
    return input;
  }
  const ownQuote = field("Quote", 220);
  const ownWho = field("Who says it (optional)", 60);
  const ownHook = field("Hook line (leave empty for none)", 80);
  const ownUse = make("button", "Use my quote", "secondary");
  const ownError = make("p", null, "why");
  ownUse.addEventListener("click", function () {
    const text = ownQuote.value.trim();
    ownError.textContent = text ? "" : "Type your quote first.";
    if (!text) return;
    select({ quote: text, character: ownWho.value.trim(), hook: ownHook.value.trim(), mood: "relatable", music_terms: [] },
           own, ownUse, "Selected (click again after editing)");
  });
  own.appendChild(ownUse);
  own.appendChild(ownError);
  cards.push({ node: own, button: ownUse, text: "Use my quote" });
  quotesEl.appendChild(own);
  quotesEl.appendChild(toPictures);

  picturesEl.appendChild(make("h3", "Pictures and cover"));
  chosenImages = [];
  const picker = make("div");
  picturesEl.appendChild(picker);
  showPicker(picker);
  picturesEl.appendChild(nextButton("Next: make the reel", 4));

  reelEl.appendChild(make("h3", "Reel"));
  reelEl.appendChild(musicLabel);
  reelEl.appendChild(moodLabel);
  reelEl.appendChild(reelBtn);
  reelEl.appendChild(reelBox);

  reelEl.appendChild(make("h3", "Caption"));
  const box = make("textarea");
  captionBox = box;
  currentCredit = "";
  box.value = data.caption + "\\n\\n" + data.hashtags.join(" ");
  reelEl.appendChild(box);
  const copy = make("button", "Copy caption", "secondary");
  copy.style.marginTop = "8px";
  copy.addEventListener("click", function () {
    navigator.clipboard.writeText(box.value).then(
      function () { copy.textContent = "Copied"; },
      function () { copy.textContent = "Copy failed"; }
    );
  });
  reelEl.appendChild(copy);
}

const suggestEl = document.getElementById("suggestEl");
let typingTimer = null;
let latestSearch = 0;

function clearSuggestions() {
  clearTimeout(typingTimer);
  latestSearch += 1;
  suggestEl.textContent = "";
}

async function loadMovie(query) {
  clearSuggestions();
  resetSteps();
  statusEl.textContent = "Searching…";
  resultEl.textContent = "";
  try {
    const res = await fetch("/api/movie?" + query);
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
}

inputEl.addEventListener("input", function () {
  clearSuggestions();
  const text = inputEl.value.trim();
  if (text.length < 2) return;
  const mine = latestSearch;
  typingTimer = setTimeout(async function () {
    try {
      const res = await fetch("/api/suggest?title=" + encodeURIComponent(text));
      if (!res.ok) return;
      const movies = await res.json();
      if (mine !== latestSearch) return;
      movies.forEach(function (m) {
        const item = make("button");
        item.type = "button";
        if (m.thumb) {
          const img = make("img");
          img.src = m.thumb;
          img.alt = "";
          item.appendChild(img);
        } else {
          item.appendChild(make("span", null, "blank"));
        }
        item.appendChild(make("span", m.title + " (" + m.year + ")"));
        item.addEventListener("click", function () {
          inputEl.value = m.title;
          loadMovie("movie_id=" + m.id);
        });
        suggestEl.appendChild(item);
      });
    } catch (err) {}
  }, 300);
});

formEl.addEventListener("submit", async function (event) {
  event.preventDefault();
  const title = inputEl.value.trim();
  if (!title) return;
  loadMovie("title=" + encodeURIComponent(title));
});
</script>
</body>
</html>
"""
