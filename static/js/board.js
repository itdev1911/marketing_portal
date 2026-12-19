// Канбан-доска задач: перенос карточек между колонками (HTML5 drag & drop, без библиотек).
// Статус сохраняется на сервере запросом POST; при ошибке карточка возвращается на место.
(function () {
  "use strict";
  var board = document.getElementById("board");
  if (!board) return;
  var msg = document.getElementById("board-msg");
  var dragged = null;

  function moveUrl(id) {
    return board.dataset.moveUrl.replace("/0/", "/" + id + "/");
  }

  function show(text, isError) {
    msg.textContent = text;
    msg.className = "board-msg" + (isError ? " error" : " ok");
    clearTimeout(show.timer);
    show.timer = setTimeout(function () { msg.textContent = ""; msg.className = "board-msg"; }, 3000);
  }

  function updateCounts() {
    board.querySelectorAll(".board-col").forEach(function (col) {
      col.querySelector(".count").textContent = col.querySelectorAll(".task-card").length;
    });
  }

  function place(card, status, zone) {
    zone.appendChild(card);
    card.dataset.status = status;
    card.querySelector("select.move").value = status;
    updateCounts();
  }

  // Переносит карточку и сохраняет статус на сервере
  function move(card, status) {
    var prevStatus = card.dataset.status;
    if (prevStatus === status) return;
    var prevZone = card.parentElement;
    var zone = board.querySelector('.board-col[data-status="' + status + '"] .dropzone');
    place(card, status, zone);
    fetch(moveUrl(card.dataset.id), {
      method: "POST",
      credentials: "same-origin",
      headers: {
        "X-CSRFToken": board.dataset.csrf,
        "Content-Type": "application/x-www-form-urlencoded"
      },
      body: "status=" + encodeURIComponent(status)
    }).then(function (r) {
      if (!r.ok) throw new Error("HTTP " + r.status);
      return r.json();
    }).then(function (data) {
      show("Задача перемещена: " + data.label, false);
    }).catch(function () {
      place(card, prevStatus, prevZone);
      show("Не удалось переместить задачу", true);
    });
  }

  board.addEventListener("dragstart", function (e) {
    var card = e.target.closest ? e.target.closest(".task-card") : null;
    if (!card) return;
    dragged = card;
    card.classList.add("dragging");
    e.dataTransfer.effectAllowed = "move";
    e.dataTransfer.setData("text/plain", card.dataset.id);
  });

  board.addEventListener("dragend", function () {
    if (dragged) dragged.classList.remove("dragging");
    dragged = null;
    board.querySelectorAll(".board-col").forEach(function (c) { c.classList.remove("over"); });
  });

  board.addEventListener("dragover", function (e) {
    var col = e.target.closest(".board-col");
    if (!col || !dragged) return;
    e.preventDefault(); // разрешаем сброс
    col.classList.add("over");
  });

  board.addEventListener("dragleave", function (e) {
    var col = e.target.closest(".board-col");
    if (col && !col.contains(e.relatedTarget)) col.classList.remove("over");
  });

  board.addEventListener("drop", function (e) {
    var col = e.target.closest(".board-col");
    if (!col || !dragged) return;
    e.preventDefault();
    col.classList.remove("over");
    move(dragged, col.dataset.status);
  });

  // Запасной способ (клавиатура, сенсорные экраны): выбор статуса в списке на карточке
  board.addEventListener("change", function (e) {
    if (!e.target.classList.contains("move")) return;
    move(e.target.closest(".task-card"), e.target.value);
  });
})();
