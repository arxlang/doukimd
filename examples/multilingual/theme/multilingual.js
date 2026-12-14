// Load after the local Lunr core, stemmer support, Spanish, Portuguese and multi.
(() => {
  "use strict";
  const dialog = document.getElementById("search-dialog");
  if (!dialog) return;
  const fold = (value) => value.normalize("NFKD").replace(/\p{M}/gu, "").toLowerCase();
  const tokens = (text) => fold(text).replace(/[^\p{L}\p{N}_]+/gu, " ");

  dialog.doukimdSearchIndex = (records) => {
    const index = lunr(function () {
      this.use(lunr.multiLanguage("en", "es", "pt"));
      this.ref("id");
      this.field("title", { boost: 10 });
      this.field("text");
      records.forEach(({ title, text }, id) => {
        this.add({ id: String(id), title: tokens(title), text: tokens(text) });
      });
    });
    // Wildcard queries bypass stemming. Pass literal terms through the same
    // pipeline as the index, with no query syntax supplied by the reader.
    return (words) => index.query((query) => {
      for (const word of new Set(words.map(fold))) {
        query.term(word, { presence: lunr.Query.presence.REQUIRED });
      }
    }).map((match) => Number(match.ref));
  };
})();
