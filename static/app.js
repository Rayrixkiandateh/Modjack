/* Modjack — interaksi kecil, tanpa dependensi. */
(function () {
  "use strict";

  // Flash: tombol tutup + hilang otomatis
  document.querySelectorAll("[data-flash]").forEach(function (el) {
    var close = el.querySelector("[data-flash-close]");
    function hide() {
      el.classList.add("is-hiding");
      window.setTimeout(function () { el.remove(); }, 260);
    }
    if (close) close.addEventListener("click", hide);
    window.setTimeout(hide, 6500);
  });

  // Filter game/sortir langsung submit
  document.querySelectorAll("form[data-autosubmit] select").forEach(function (select) {
    select.addEventListener("change", function () {
      select.form.submit();
    });
  });

  // Isi otomatis akun demo
  var demoBtn = document.querySelector("[data-fill-demo]");
  if (demoBtn) {
    demoBtn.addEventListener("click", function () {
      var id = document.getElementById("identifier");
      var pw = document.getElementById("password");
      if (id) id.value = "demo@modjack.id";
      if (pw) pw.value = "modjack123";
      if (pw) pw.focus();
    });
  }

  // Drop zone unggah file
  document.querySelectorAll("[data-drop]").forEach(function (zone) {
    var form = zone.closest("form");
    var input = form ? form.querySelector('input[type="file"]') : null;
    if (!input) return;

    zone.addEventListener("click", function () { input.click(); });

    ["dragenter", "dragover"].forEach(function (evt) {
      zone.addEventListener(evt, function (e) {
        e.preventDefault();
        zone.classList.add("is-over");
      });
    });
    ["dragleave", "drop"].forEach(function (evt) {
      zone.addEventListener(evt, function (e) {
        e.preventDefault();
        zone.classList.remove("is-over");
      });
    });
    zone.addEventListener("drop", function (e) {
      if (e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files.length) {
        input.files = e.dataTransfer.files;
        var strong = zone.querySelector("strong");
        if (strong) strong.textContent = e.dataTransfer.files[0].name;
      }
    });
    input.addEventListener("change", function () {
      var strong = zone.querySelector("strong");
      if (strong && input.files.length) strong.textContent = input.files[0].name;
    });
  });
})();
