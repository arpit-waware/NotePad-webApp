
const noteForm = document.getElementById("noteForm");

const titleInput = document.getElementById("noteTitle");
const contentInput = document.getElementById("noteContent");

const notesContainer = document.getElementById("notesContainer");
const message = document.getElementById("message");
const saveBtn = document.getElementById("saveBtn");

const csrfToken = document.querySelector(
    'meta[name="csrf-token"]'
).content;


// Common API request function
async function apiRequest(url, options = {}) {

    const response = await fetch(url, {
        ...options,

        headers: {
            "X-CSRFToken": csrfToken,
            ...options.headers
        }
    });

    if (response.status === 401) {
        alert("Your session has expired. Please log in again.");
        window.location.href = "/login";
        throw new Error("Session expired");
    }

    return response;
}


// Load notes
async function loadNotes() {

    try {

        const response = await apiRequest("/api/notes");

        if (!response.ok) {
            throw new Error("Unable to load notes.");
        }

        const notes = await response.json();

        notesContainer.replaceChildren();

        if (notes.length === 0) {

            const empty = document.createElement("p");

            empty.className = "empty-message";
            empty.textContent = "No notes yet. Create your first note!";

            notesContainer.appendChild(empty);

            return;
        }

        notes.forEach(note => {

            const card = document.createElement("div");
            card.className = "note-card";

            const title = document.createElement("h3");
            title.textContent = note.title;

            const content = document.createElement("p");
            content.textContent = note.content;

            const date = document.createElement("small");
            date.textContent = "Created: " + note.created_at;

            const deleteBtn = document.createElement("button");

            deleteBtn.className = "delete-btn";
            deleteBtn.textContent = "Delete";

            deleteBtn.addEventListener("click", () => {
                deleteNote(note.id);
            });

            card.append(title, content, date, deleteBtn);

            notesContainer.appendChild(card);

        });

    } catch (error) {

        if (error.message !== "Session expired") {
            notesContainer.textContent =
                "Unable to load notes. Please try again.";
        }

    }
}


// Save note
noteForm.addEventListener("submit", async function(event) {

    event.preventDefault();

    const title = titleInput.value.trim();
    const content = contentInput.value.trim();

    if (!title || !content) {
        message.textContent = "Please fill in both fields.";
        return;
    }

    saveBtn.disabled = true;
    message.textContent = "Saving note...";

    try {

        const response = await apiRequest("/api/notes", {

            method: "POST",

            headers: {
                "Content-Type": "application/json"
            },

            body: JSON.stringify({
                title: title,
                content: content
            })

        });

        const result = await response.json();

        if (!response.ok) {
            throw new Error(result.error || "Unable to save note.");
        }

        noteForm.reset();

        message.textContent = "Note saved successfully!";

        await loadNotes();

    } catch (error) {

        if (error.message !== "Session expired") {
            message.textContent = error.message;
        }

    } finally {

        saveBtn.disabled = false;

    }

});


// Delete note
async function deleteNote(id) {

    if (!confirm("Are you sure you want to delete this note?")) {
        return;
    }

    try {

        const response = await apiRequest(`/api/notes/${id}`, {
            method: "DELETE"
        });

        const result = await response.json();

        if (!response.ok) {
            throw new Error(result.error || "Unable to delete note.");
        }

        message.textContent = "Note deleted successfully!";

        await loadNotes();

    } catch (error) {

        if (error.message !== "Session expired") {
            message.textContent = error.message;
        }

    }

}


// Load notes when dashboard opens
loadNotes();

