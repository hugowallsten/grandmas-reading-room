/*
 * Mormor (Grandma på engelska). Figuren, hennes repliker på svenska och engelska, och lånekortet hon pratar genom.
 *
 * Den här filen vet inget om böcker eller uppläsning. app.js bestämmer vad hon säger och när.
 * Figuren ligger som <template id="mormor-art"> i index.html och klonas in i varje .mormor-fig.
 * Uttrycken styrs med data-mood på figuren eller på närmaste .mormor-say:
 *   idle (väntar), reading (läser), paused, listening, happy, confused, working (stämplar)
 */
const Mormor = (() => {
  /* Minst tre av varje, på båda språken. Samma replik kommer aldrig två gånger i rad. */
  const LINES = {
    sv: {
      welcome: [
        "Välkommen in, min vän. Dra ut en låda i katalogen, så läser jag för dig.",
        "Nämen, där är du ju. Vilken bok blir det i dag?",
        "Kom in i värmen. Välj ett lånekort, så sätter vi oss och läser.",
        "Så roligt att du tittar in. Böckerna står där de brukar.",
      ],
      back: [
        "Så, då ställer vi tillbaka den. Jag minns var vi var.",
        "Det var en fin stund. Vill du ha en bok till, eller en kopp te?",
        "Bokmärket sitter kvar, min vän. Välj vad du vill härnäst.",
      ],
      empty: [
        "Här var det tomt, ser du.",
        "Så så, inga böcker än. Det ordnar vi.",
        "Lådan är tom, min vän. Men det är bara roligt att börja från början.",
      ],
      working: [
        "Ett ögonblick, min vän.",
        "Vänta lite, jag ska bara stämpla kortet.",
        "Ja, nu bläddrar jag så fort jag kan.",
        "Sätt dig så länge, det här går snart.",
      ],
      error: [
        "Ja du, där blev det visst fel.",
        "Oj då, min vän. Det där gick inte som jag tänkt.",
        "Nämen. Nu får vi titta på det här tillsammans.",
        "Så så, ingen fara. Men det blev inte rätt.",
      ],
      done: [
        "Så, nu är den boken läst. Vad duktiga vi har varit.",
        "Sista sidan, min vän. Det där var en fin bok.",
        "Slut för den här gången. Nu har vi förtjänat en kopp te.",
      ],
      lap: [
        "Ett varv till är läst. Vi tar det från början igen.",
        "Så, där var slutet. Nu läser vi om den, det blir bara bättre.",
        "Bra lyssnat, min vän. Vi börjar om från första sidan.",
      ],
      ready: [
        "Nu sätter vi oss och läser. Tryck på Spela när du sitter bra.",
        "Jag har glasögonen på. Säg till, så börjar jag.",
        "Boken ligger uppslagen, min vän. Tryck på Spela, så läser jag.",
      ],
      paused: [
        "Vi tar en liten paus. Säg till när du vill att jag fortsätter.",
        "Jag håller fingret på raden så länge.",
        "Vill du ha en kopp te till? Jag väntar här.",
        "Så så, ingen brådska. Jag vet var vi är.",
      ],
      listening: [
        "Jag lyssnar, min vän. Säg paus, start eller spola tillbaka.",
        "Ja, vad ville du säga? Jag hör dig.",
        "Jag har örat hos dig. Säg paus eller start, så gör jag det.",
      ],
      bye: [
        "Hej då, min vän. Klä dig varmt.",
        "Tack för i dag. Välkommen tillbaka när du vill.",
        "Ha det så gott. Jag ställer tillbaka böckerna.",
      ],
    },
    en: {
      welcome: [
        "There you are, dear. Pull out a drawer in the catalog, and I'll read to you.",
        "Well now, look who it is. Which book shall it be today?",
        "Come in out of the cold. Pick a library card, and let's sit down and read together.",
        "How lovely of you to drop by. The books are right where they always are.",
      ],
      back: [
        "There, back on the shelf it goes. I remember where we were.",
        "That was a lovely while. Would you like another book, or shall I put the kettle on?",
        "The bookmark is still in its place, dear. Choose whatever you like next.",
      ],
      empty: [
        "Well, it's rather bare in here, isn't it.",
        "There, there, no books yet. We'll soon put that right.",
        "The drawer is empty, dear. But there's nothing nicer than starting from the beginning.",
      ],
      working: [
        "One moment, dear.",
        "Just a tick, I only need to stamp the card.",
        "Yes, yes, I'm turning the pages as fast as I can.",
        "Do sit down in the meantime, this won't take long.",
      ],
      error: [
        "Oh dear, that didn't work.",
        "Goodness me, dear. That didn't go the way I meant it to.",
        "Well, I never. Let's have a look at this together.",
        "There, there, no harm done. But it didn't come out right.",
      ],
      done: [
        "There, that book is read. Haven't we done well.",
        "The last page, dear. That was a lovely book.",
        "That's all for this time. I think we've earned a cup of tea.",
      ],
      lap: [
        "One more time through. Let's take it from the top again.",
        "And there was the ending. Now we'll read it again, it only gets better.",
        "Well listened, dear. We'll start over from the first page.",
      ],
      ready: [
        "Let's sit down and read together. Press Play when you're comfortable.",
        "I've got my glasses on. Just say the word, and I'll begin.",
        "The book is open, dear. Press Play, and I'll read to you.",
      ],
      paused: [
        "We'll take a little break. Tell me when you'd like me to go on.",
        "I'll keep my finger on the line in the meantime.",
        "Shall I put the kettle on? I'll wait right here.",
        "There, there, no hurry. I know where we are.",
      ],
      listening: [
        "I'm listening, dear. Say pause, start or rewind.",
        "Yes, what was it you wanted to say? I can hear you.",
        "I'm all ears. Say pause or start, and I'll do just that.",
      ],
      bye: [
        "Goodbye, dear. Wrap up warm.",
        "Thank you for today. Come back whenever you like.",
        "Take good care. I'll put the books back.",
      ],
    },
  };

  const last = {};
  let serial = 0;

  function pools() {
    return LINES[I18n.lang()] || LINES.sv;
  }

  function line(kind) {
    const pool = pools()[kind] || [];
    if (!pool.length) return "";
    const slot = `${I18n.lang()}:${kind}`;
    let at = Math.floor(Math.random() * pool.length);
    if (pool.length > 1 && at === last[slot]) at = (at + 1) % pool.length;
    last[slot] = at;
    return pool[at];
  }

  /* Det appen vill säga, med mormors egna ord först när något väntar eller har gått fel. */
  function voice(text, mood) {
    const body = String(text || "").trim();
    if (!body) return "";
    if (mood === "working") return `${line("working")} ${body}`;
    if (mood === "confused") return `${line("error")} ${body}`;
    return body;
  }

  /* Ett datum som en datumstämpel: 08 MAR 2026 på svenska, MAR 08 2026 på engelska. Dagens datum om inget anges. */
  function stamp(iso) {
    const found = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(iso || ""));
    if (!found) {
      const now = new Date();
      return I18n.stamp(now.getFullYear(), now.getMonth() + 1, now.getDate());
    }
    return I18n.stamp(found[1], Number(found[2]), found[3]);
  }

  /* Lägger figuren i varje tom .mormor-fig. Varje kopia får en egen färgtoning, så id:n inte krockar. */
  function dress(root) {
    const art = document.querySelector("#mormor-art");
    if (!art) return;
    (root || document).querySelectorAll(".mormor-fig").forEach((host) => {
      if (host.querySelector("svg")) return;
      const copy = art.content.cloneNode(true);
      const id = `mormor-skin-${serial += 1}`;
      const skin = copy.querySelector("linearGradient");
      const body = copy.querySelector(".m-body");
      if (skin && body) {
        skin.id = id;
        body.setAttribute("fill", `url(#${id})`);
      }
      host.appendChild(copy);
    });
  }

  function setMood(host, mood) {
    if (!host || host.dataset.mood === mood) return;
    host.dataset.mood = mood;
    host.classList.remove("in-step");
  }

  /* Ögonen går från vänster till höger över raden. share är 0 till 1. */
  function look(host, share) {
    if (!host) return;
    const at = Math.min(1, Math.max(0, Number(share) || 0));
    host.style.setProperty("--look", (at * 2 - 1).toFixed(2));
  }

  /* Ett ord sägs: munnen öppnas eller stängs. Tills första ordet kommer rör den sig av sig själv. */
  function beat(host) {
    if (!host) return;
    host.classList.add("in-step");
    host.dataset.beat = host.dataset.beat === "1" ? "0" : "1";
  }

  return {
    line,
    voice,
    stamp,
    dress,
    setMood,
    look,
    beat,
    kinds: () => Object.keys(pools()),
    count: (kind) => (pools()[kind] || []).length,
    langs: () => Object.keys(LINES),
    countIn: (lang, kind) => ((LINES[lang] || {})[kind] || []).length,
  };
})();
