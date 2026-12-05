// Odškrtnutie úlohy bez načítania stránky.
// Formulár na odškrtnutie (class="toggle-form") by inak stránku znova načítal a hotová úloha
// by hneď zmizla zo zoznamu. Tu formulár odošleme na pozadí (fetch) a iba zmeníme vzhľad riadku.
// Úloha tak ostane na mieste (preškrtnutá), kým používateľ stránku neobnoví.
// Bez JavaScriptu formulár funguje aj naďalej po starom.

document.addEventListener("submit", async (event) => {
  const form = event.target;
  if (!form.classList.contains("toggle-form")) return;

  event.preventDefault();  // zastaví bežné odoslanie formulára (a tým aj načítanie stránky)
  const row = form.closest("[data-task]");  // riadok úlohy, ktorý budeme meniť
  const button = form.querySelector("button");
  button.disabled = true;  // zabráni dvojkliku, kým čakáme na odpoveď servera

  try {
    const response = await fetch(form.action, {
      method: "POST",
      body: new FormData(form),  // pošle aj skrytý CSRF token
      headers: { "X-Requested-With": "fetch" },  // podľa toho server vie, že má vrátiť JSON
    });
    if (!response.ok) throw new Error(response.status);
    const data = await response.json();

    // podľa odpovede servera prepneme vzhľad: hotová = zelené ✓ a preškrtnutý text
    row.classList.toggle("done", data.done);
    button.textContent = data.done ? "✓" : "";
    button.setAttribute("aria-label", data.done ? "Mark as not done" : "Mark as done");
  } catch (error) {
    // keď sa niečo pokazí (napr. vypadol internet), radšej formulár odošleme normálne
    form.submit();
  } finally {
    button.disabled = false;
  }
});
