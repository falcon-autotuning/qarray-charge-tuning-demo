import anywidget
import traitlets


class SortableWaypoints(anywidget.AnyWidget):
    rows = traitlets.List([]).tag(sync=True)

    # Events sent to Python.
    event = traitlets.Dict({}).tag(sync=True)
    revision = traitlets.Int(0).tag(sync=True)

    _esm = """
    import Sortable from "https://esm.sh/sortablejs@1.15.6";

    function render({ model, el }) {
        let sortable = null;

        function emitEvent(type, payload) {
            model.set("event", {
                type,
                ...payload
            });

            model.set(
                "revision",
                model.get("revision") + 1
            );

            model.save_changes();
        }

        function draw() {
            if (sortable) {
                sortable.destroy();
                sortable = null;
            }

            el.replaceChildren();

            const rows = model.get("rows") || [];

            if (rows.length === 0) {
                el.textContent = "No waypoints available.";
                return;
            }

            const container = document.createElement("div");
            container.className = "waypoint-container";

            const table = document.createElement("table");
            table.className = "waypoint-table";

            const thead = document.createElement("thead");
            const headerRow = document.createElement("tr");

            const columns = [
                "Sequence",
                "Waypoint",
                "Primary Gate",
                ...Object.keys(rows[0]).filter(
                    key =>
                        key !== "Sequence" &&
                        key !== "Waypoint" &&
                        key !== "Primary Gate" &&
                        key !== "_active"
                )
            ];

            const dragHeader = document.createElement("th");
            dragHeader.textContent = "";
            headerRow.appendChild(dragHeader);

            columns.forEach(column => {
                const th = document.createElement("th");
                th.textContent = column;
                headerRow.appendChild(th);
            });

            const actionHeader = document.createElement("th");
            actionHeader.textContent = "Actions";
            headerRow.appendChild(actionHeader);

            thead.appendChild(headerRow);

            const tbody = document.createElement("tbody");

            rows.forEach((row, index) => {
                const tr = document.createElement("tr");
                tr.dataset.index = String(index);

                if (row._active) {
                    tr.classList.add("active-waypoint");
                }

                // Drag handle.
                const handleCell = document.createElement("td");
                handleCell.className = "drag-handle";
                handleCell.textContent = "☰";
                handleCell.title = "Drag to reorder";
                tr.appendChild(handleCell);

                columns.forEach(column => {
                    const td = document.createElement("td");

                    if (column === "Waypoint") {
                        const input = document.createElement("input");

                        input.type = "text";
                        input.className = "waypoint-name-input";
                        input.value = row[column] ?? "";

                        input.addEventListener("change", () => {
                            const name = input.value.trim();

                            if (!name) {
                                input.value = row[column] ?? "";
                                return;
                            }

                            emitEvent("rename", {
                                index,
                                name
                            });
                        });

                        td.appendChild(input);
                    } else {
                        td.textContent = row[column] ?? "";
                    }

                    tr.appendChild(td);
                });

                // Delete button.
                const actionCell = document.createElement("td");

                const deleteButton = document.createElement("button");
                deleteButton.type = "button";
                deleteButton.className = "delete-waypoint";
                deleteButton.textContent = "×";
                deleteButton.title = "Delete waypoint";
                deleteButton.setAttribute(
                    "aria-label",
                    `Delete waypoint ${row.Waypoint}`
                );

                deleteButton.disabled = rows.length <= 1;

                deleteButton.addEventListener("click", () => {
                    emitEvent("delete", {
                        index
                    });
                });

                actionCell.appendChild(deleteButton);
                tr.appendChild(actionCell);

                tbody.appendChild(tr);
            });

            table.appendChild(thead);
            table.appendChild(tbody);
            container.appendChild(table);
            el.appendChild(container);

            sortable = Sortable.create(tbody, {
                animation: 150,
                handle: ".drag-handle",
                ghostClass: "drag-ghost",

                onEnd: function(event) {
                    if (event.oldIndex === event.newIndex) {
                        return;
                    }

                    const order = Array.from(
                        tbody.querySelectorAll("tr")
                    ).map(tr => Number(tr.dataset.index));

                    emitEvent("reorder", {
                        order
                    });
                }
            });
        }

        const onRowsChanged = () => draw();

        model.on("change:rows", onRowsChanged);

        draw();

        return () => {
            if (sortable) {
                sortable.destroy();
            }

            model.off("change:rows", onRowsChanged);
        };
    }

    export default { render };
    """

    _css = """
    .waypoint-container {
        width: 100%;
        overflow-x: auto;
    }

    .waypoint-table {
        width: 100%;
        border-collapse: collapse;
        font-size: 13px;
    }

    .waypoint-table th,
    .waypoint-table td {
        padding: 9px 12px;
        border-bottom: 1px solid #8884;
        text-align: left;
        white-space: nowrap;
    }

    .waypoint-table th {
        font-weight: 600;
        background: #8881;
    }

    .waypoint-table tbody tr:hover {
        background: #8882;
    }

    .active-waypoint {
        background: rgba(34, 197, 94, 0.12);
    }

    .drag-handle {
        cursor: grab;
        font-size: 18px;
        color: #888;
        user-select: none;
        touch-action: none;
    }

    .drag-handle:active {
        cursor: grabbing;
    }

    .drag-ghost {
        opacity: 0.4;
        background: rgba(59, 130, 246, 0.2);
    }

    .waypoint-name-input {
        min-width: 120px;
        max-width: 180px;
        padding: 5px 8px;
        border: 1px solid #8885;
        border-radius: 4px;
        background: transparent;
        color: inherit;
        font: inherit;
    }

    .waypoint-name-input:focus {
        outline: 2px solid #3b82f6;
        outline-offset: 1px;
    }

    .delete-waypoint {
        border: none;
        background: transparent;
        color: #ef4444;
        cursor: pointer;
        font-size: 22px;
        font-weight: 600;
        padding: 2px 10px;
        border-radius: 4px;
    }

    .delete-waypoint:hover:not(:disabled) {
        background: rgba(239, 68, 68, 0.15);
    }

    .delete-waypoint:disabled {
        opacity: 0.25;
        cursor: not-allowed;
    }
    """
