const collectionSelect = document.querySelector("#collection");
const documentsList = document.querySelector("#documents");
const messages = document.querySelector("#messages");
const uploadForm = document.querySelector("#upload-form");
const chatForm = document.querySelector("#chat-form");
const questionInput = document.querySelector("#question");
const conversation = [];

async function api(url, options = {}) {
  const response = await fetch(url, options);
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(body.error || `Request failed (${response.status})`);
  }
  return response.status === 204 ? null : response.json();
}

function currentCollection() {
  return collectionSelect.value;
}

async function refreshDocuments() {
  const docs = await api(`/api/documents?collection_id=${encodeURIComponent(currentCollection())}`);
  documentsList.replaceChildren();
  for (const doc of docs) {
    const item = document.createElement("li");
    const title = document.createElement("span");
    title.textContent = doc.title;
    title.title = doc.source;
    const remove = document.createElement("button");
    remove.type = "button";
    remove.className = "remove";
    remove.textContent = "×";
    remove.setAttribute("aria-label", `Remover ${doc.title}`);
    remove.addEventListener("click", async () => {
      try {
        await api(`/api/documents/${doc.id}?collection_id=${encodeURIComponent(currentCollection())}`, {
          method: "DELETE",
        });
        await refreshDocuments();
      } catch (error) {
        showError(error.message);
      }
    });
    item.append(title, remove);
    documentsList.append(item);
  }
  if (!docs.length) {
    const empty = document.createElement("li");
    empty.className = "empty";
    empty.textContent = "Nenhum documento ainda";
    documentsList.append(empty);
  }
}

function appendMessage(role, text, sources = []) {
  const wrapper = document.createElement("article");
  wrapper.className = `message ${role}`;
  const label = document.createElement("strong");
  label.textContent = role === "user" ? "Você" : "L-ai";
  const content = document.createElement("p");
  content.textContent = text;
  wrapper.append(label, content);
  if (sources.length) {
    const sourceBox = document.createElement("div");
    sourceBox.className = "sources";
    const heading = document.createElement("strong");
    heading.textContent = "Trechos recuperados";
    sourceBox.append(heading);
    for (const [index, source] of sources.entries()) {
      const details = document.createElement("details");
      const summary = document.createElement("summary");
      summary.textContent = `[${source.label || `Source ${index + 1}`}] ${source.title}`;
      details.append(summary);
      const citation = document.createElement("p");
      // Source documents are untrusted. Render text and only permit web links.
      let sourceUrl;
      try { sourceUrl = new URL(source.source); } catch (_) { sourceUrl = null; }
      if (sourceUrl && ["http:", "https:"].includes(sourceUrl.protocol)) {
        const link = document.createElement("a");
        link.href = sourceUrl.href;
        link.target = "_blank";
        link.rel = "noopener noreferrer";
        link.textContent = source.source;
        citation.append(link);
      } else {
        citation.textContent = source.source;
      }
      const excerpt = document.createElement("pre");
      excerpt.className = "source-excerpt";
      excerpt.textContent = source.content;
      details.append(citation, excerpt);
      sourceBox.append(details);
    }
    wrapper.append(sourceBox);
  }
  messages.append(wrapper);
  wrapper.scrollIntoView({ block: "end", behavior: "smooth" });
}

function showError(message) {
  appendMessage("error", message);
}

collectionSelect.addEventListener("change", () => {
  conversation.length = 0;
  messages.replaceChildren();
  const welcome = document.createElement("div");
  welcome.className = "welcome";
  const heading = document.createElement("h3");
  heading.textContent = "Como posso ajudar?";
  const description = document.createElement("p");
  description.textContent = "Adicione documentos ao lado e faça uma pergunta. As respostas incluem fontes quando houver conteúdo relevante.";
  welcome.append(heading, description);
  messages.append(welcome);
  refreshDocuments().catch((error) => showError(error.message));
});

uploadForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const button = uploadForm.querySelector("button");
  button.disabled = true;
  const data = new FormData(uploadForm);
  data.append("collection_id", currentCollection());
  try {
    const result = await api("/api/documents", { method: "POST", body: data });
    appendMessage("assistant", `Documento indexado: ${result.title}`);
    uploadForm.reset();
    await refreshDocuments();
  } catch (error) {
    showError(error.message);
  } finally {
    button.disabled = false;
  }
});

chatForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const question = questionInput.value.trim();
  if (!question) return;
  appendMessage("user", question);
  conversation.push({ role: "user", content: question });
  questionInput.value = "";
  const button = chatForm.querySelector("button");
  button.disabled = true;
  try {
    const result = await api("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        question,
        collection_id: currentCollection(),
        history: conversation.slice(-11, -1),
      }),
    });
    appendMessage("assistant", result.answer, result.sources);
    conversation.push({ role: "assistant", content: result.answer });
  } catch (error) {
    conversation.pop();
    showError(error.message);
  } finally {
    button.disabled = false;
    questionInput.focus();
  }
});

api("/api/collections")
  .then((collections) => {
    collectionSelect.replaceChildren();
    for (const collection of collections) {
      const option = document.createElement("option");
      option.value = collection.id;
      option.textContent = collection.name;
      collectionSelect.append(option);
    }
    return refreshDocuments();
  })
  .catch((error) => showError(error.message));
