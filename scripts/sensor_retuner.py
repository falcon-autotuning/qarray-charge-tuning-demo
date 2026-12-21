import anywidget
import traitlets


class SensorRetuner(anywidget.AnyWidget):
    sensor_name = traitlets.Unicode("").tag(sync=True)

    voltages = traitlets.List([]).tag(sync=True)
    signal = traitlets.List([]).tag(sync=True)

    selected_voltage = traitlets.Float(0.0).tag(sync=True)
    auto_voltage = traitlets.Float(0.0).tag(sync=True)
    apply_revision = traitlets.Int(0).tag(sync=True)

    selection_revision = traitlets.Int(0).tag(sync=True)
    selection_context = traitlets.Unicode("").tag(sync=True)

    _esm = r"""
    function render({ model, el }) {
        const NS = "http://www.w3.org/2000/svg";

        const W = 600;
        const H = 300;

        const margin = {
            left: 85,
            right: 25,
            top: 20,
            bottom: 55
        };

        const plotWidth = W - margin.left - margin.right;
        const plotHeight = H - margin.top - margin.bottom;

        const root = document.createElement("div");
        root.className = "sensor-retuner";

        const header = document.createElement("div");
        header.className = "sensor-header";

        const title = document.createElement("strong");

        const valueLabel = document.createElement("span");
        valueLabel.className = "sensor-voltage";

        header.append(title, valueLabel);

        const svg = document.createElementNS(NS, "svg");

        svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
        svg.setAttribute("role", "img");
        svg.setAttribute(
            "aria-label",
            "Sensor response versus gate voltage"
        );

        svg.style.width = "100%";
        svg.style.height = "auto";
        svg.style.touchAction = "none";

        const gradientPanel = document.createElement("div");
        gradientPanel.className = "sensor-gradient-panel";

        const signedGradientLabel = document.createElement("span");
        const absoluteGradientLabel = document.createElement("span");
        const maximumGradientLabel = document.createElement("span");

        gradientPanel.append(
            signedGradientLabel,
            absoluteGradientLabel,
            maximumGradientLabel
        );

        const footer = document.createElement("div");
        footer.className = "sensor-footer";

        const autoButton = document.createElement("button");
        autoButton.type = "button";
        autoButton.textContent = "Auto Tune";

        const applyButton = document.createElement("button");

        applyButton.type = "button";
        applyButton.textContent = "Apply Sensor Tuning";

        const numberInput = document.createElement("input");
        numberInput.type = "number";
        numberInput.step = "0.00001";
        numberInput.setAttribute(
            "aria-label",
            "Selected sensor voltage in volts"
        );

        const unit = document.createElement("span");
        unit.textContent = "V";

        footer.append(
            autoButton,
            applyButton,
            numberInput,
            unit
        );

        root.append(
            header,
            svg,
            gradientPanel,
            footer
        );

        el.replaceChildren(root);

        let xMin = 0;
        let xMax = 1;

        let dragging = false;
        let dragVoltage = null;

        let selectedLine = null;
        let hitTarget = null;

        let xs = [];
        let ys = [];
        let gradients = [];

        let maximumGradient = 0;

        function createSVG(tag, attrs = {}) {
            const node = document.createElementNS(NS, tag);

            for (const [key, value] of Object.entries(attrs)) {
                node.setAttribute(key, String(value));
            }

            return node;
        }

        function clamp(value, min, max) {
            return Math.max(min, Math.min(max, value));
        }

        function xToPixel(x) {
            return (
                margin.left +
                ((x - xMin) / (xMax - xMin)) * plotWidth
            );
        }

        function pixelToX(px) {
            return (
                xMin +
                ((px - margin.left) / plotWidth) *
                (xMax - xMin)
            );
        }

        function formatNumber(value) {
            if (!Number.isFinite(value)) {
                return "N/A";
            }

            if (Math.abs(value) >= 10000) {
                return value.toExponential(3);
            }

            return value.toFixed(3);
        }

        function calculateGradients() {
            gradients = [];

            if (xs.length < 2) {
                maximumGradient = 0;
                return;
            }

            for (let i = 0; i < xs.length; i++) {
                let gradient;

                if (i === 0) {
                    gradient =
                        (ys[1] - ys[0]) /
                        (xs[1] - xs[0]);

                } else if (i === xs.length - 1) {
                    gradient =
                        (ys[i] - ys[i - 1]) /
                        (xs[i] - xs[i - 1]);

                } else {
                    const dx1 = xs[i] - xs[i - 1];
                    const dx2 = xs[i + 1] - xs[i];

                    const slope1 =
                        (ys[i] - ys[i - 1]) / dx1;

                    const slope2 =
                        (ys[i + 1] - ys[i]) / dx2;

                    gradient =
                        (
                            dx2 * slope1 +
                            dx1 * slope2
                        ) / (dx1 + dx2);
                }

                gradients.push(
                    Number.isFinite(gradient)
                        ? gradient
                        : 0
                );
            }

            maximumGradient = Math.max(
                ...gradients.map(Math.abs)
            );
        }

        function interpolateGradient(voltage) {
            if (xs.length < 2 || gradients.length < 2) {
                return 0;
            }

            if (voltage <= xs[0]) {
                return gradients[0];
            }

            if (voltage >= xs[xs.length - 1]) {
                return gradients[gradients.length - 1];
            }

            let left = 0;
            let right = xs.length - 1;

            while (right - left > 1) {
                const middle = Math.floor(
                    (left + right) / 2
                );

                if (xs[middle] <= voltage) {
                    left = middle;
                } else {
                    right = middle;
                }
            }

            const fraction =
                (voltage - xs[left]) /
                (xs[right] - xs[left]);

            return (
                gradients[left] * (1 - fraction) +
                gradients[right] * fraction
            );
        }

        function updateGradientDisplay(voltage) {
            const gradient = interpolateGradient(voltage);
            const absoluteGradient = Math.abs(gradient);

            signedGradientLabel.textContent =
                `dI/dV: ${formatNumber(gradient)} a.u./V`;

            absoluteGradientLabel.textContent =
                `|dI/dV|: ${formatNumber(absoluteGradient)} a.u./V`;

            maximumGradientLabel.textContent =
                `Maximum |dI/dV|: ${formatNumber(maximumGradient)} a.u./V`;
        }

        function updateLineLocally(voltage) {
            const numeric = Number(voltage);

            if (!Number.isFinite(numeric)) {
                return;
            }

            const selected = clamp(
                numeric,
                xMin,
                xMax
            );

            const px = xToPixel(selected);

            if (selectedLine) {
                selectedLine.setAttribute("x1", px);
                selectedLine.setAttribute("x2", px);
            }

            if (hitTarget) {
                hitTarget.setAttribute("x1", px);
                hitTarget.setAttribute("x2", px);
            }

            valueLabel.textContent =
                `${selected.toFixed(5)} V`;

            numberInput.value = selected.toFixed(5);

            dragVoltage = selected;

            updateGradientDisplay(selected);
        }

        function commitSelection(voltage) {
            const numeric = Number(voltage);

            if (!Number.isFinite(numeric)) {
                return;
            }

            const selected = clamp(
                numeric,
                xMin,
                xMax
            );

            updateLineLocally(selected);

            model.set("selected_voltage", selected);

            model.set(
                "selection_revision",
                Number(
                    model.get("selection_revision") || 0
                ) + 1
            );

            model.save_changes();
        }

        function draw() {
            title.textContent = model.get("sensor_name");

            const voltages = model.get("voltages") || [];
            const signal = model.get("signal") || [];

            svg.replaceChildren();

            selectedLine = null;
            hitTarget = null;

            if (
                voltages.length < 2 ||
                voltages.length !== signal.length
            ) {
                valueLabel.textContent = "No measurement";
                return;
            }

            xs = voltages.map(Number);
            ys = signal.map(Number);

            if (
                !xs.every(Number.isFinite) ||
                !ys.every(Number.isFinite)
            ) {
                valueLabel.textContent = "Invalid measurement";
                return;
            }

            xMin = Math.min(...xs);
            xMax = Math.max(...xs);

            if (xMax <= xMin) {
                xMax = xMin + 1e-9;
            }

            let yMin = Math.min(...ys);
            let yMax = Math.max(...ys);

            if (yMax <= yMin) {
                yMax = yMin + 1e-9;
            }

            calculateGradients();

            const padding = Math.max(
                (yMax - yMin) * 0.08,
                1e-9
            );

            yMin -= padding;
            yMax += padding;

            function yToPixel(y) {
                return (
                    margin.top +
                    (1 - (y - yMin) / (yMax - yMin)) *
                    plotHeight
                );
            }

            // Plot border.
            svg.append(
                createSVG("rect", {
                    x: margin.left,
                    y: margin.top,
                    width: plotWidth,
                    height: plotHeight,
                    fill: "none",
                    stroke: "#888"
                })
            );

            // Sensor response curve.
            const points = xs.map((x, i) => {
                return `${xToPixel(x)},${yToPixel(ys[i])}`;
            }).join(" ");

            svg.append(
                createSVG("polyline", {
                    points,
                    fill: "none",
                    stroke: "#2563eb",
                    "stroke-width": 2
                })
            );

            // Selected voltage line.
            selectedLine = createSVG("line", {
                y1: margin.top,
                y2: margin.top + plotHeight,
                stroke: "#ef4444",
                "stroke-width": 3,
                "stroke-dasharray": "7 4"
            });

            hitTarget = createSVG("line", {
                y1: margin.top,
                y2: margin.top + plotHeight,
                stroke: "transparent",
                "stroke-width": 24,
                style: "cursor: ew-resize"
            });

            svg.append(selectedLine, hitTarget);

            // X-axis label.
            const xLabel = createSVG("text", {
                x: margin.left + plotWidth / 2,
                y: H - 10,
                "text-anchor": "middle",
                fill: "currentColor",
                "font-size": 14
            });

            xLabel.textContent = "Sensor gate voltage (V)";
            svg.append(xLabel);

            // Y-axis label.
            const yLabel = createSVG("text", {
                x: 20,
                y: margin.top + plotHeight / 2,
                transform: (
                    `rotate(-90 20 ${
                        margin.top + plotHeight / 2
                    })`
                ),
                "text-anchor": "middle",
                fill: "currentColor",
                "font-size": 14
            });

            yLabel.textContent = "Sensor response (a.u.)";
            svg.append(yLabel);

            // X-axis tick labels.
            for (const [x, anchor] of [
                [xMin, "start"],
                [xMax, "end"]
            ]) {
                const tick = createSVG("text", {
                    x: xToPixel(x),
                    y: H - 34,
                    "text-anchor": anchor,
                    fill: "currentColor",
                    "font-size": 12
                });

                tick.textContent = x.toFixed(4);
                svg.append(tick);
            }

            // Y-axis tick labels.
            const tickCount = 5;

            for (let i = 0; i < tickCount; i++) {
                const fraction = i / (tickCount - 1);

                const value =
                    yMin + fraction * (yMax - yMin);

                const tick = createSVG("text", {
                    x: margin.left - 8,
                    y: yToPixel(value) + 4,
                    "text-anchor": "end",
                    fill: "currentColor",
                    "font-size": 11
                });

                tick.textContent = formatNumber(value);
                svg.append(tick);
            }

            updateLineLocally(
                Number(model.get("selected_voltage"))
            );

            hitTarget.addEventListener("pointerdown", event => {
                dragging = true;

                event.preventDefault();

                hitTarget.setPointerCapture(
                    event.pointerId
                );
            });

            hitTarget.addEventListener("pointermove", event => {
                if (!dragging) {
                    return;
                }

                const rect = svg.getBoundingClientRect();

                const px =
                    (event.clientX - rect.left) *
                    W / rect.width;

                updateLineLocally(pixelToX(px));
            });

            hitTarget.addEventListener("pointerup", event => {
                if (!dragging) {
                    return;
                }

                dragging = false;

                if (
                    hitTarget.hasPointerCapture(
                        event.pointerId
                    )
                ) {
                    hitTarget.releasePointerCapture(
                        event.pointerId
                    );
                }

                commitSelection(dragVoltage);
            });

            hitTarget.addEventListener("pointercancel", () => {
                dragging = false;

                updateLineLocally(
                    model.get("selected_voltage")
                );
            });
        }

        autoButton.addEventListener("click", () => {
            commitSelection(model.get("auto_voltage"));
        });

        applyButton.addEventListener("click", () => {
            // Use the currently selected red-line position.
            const selected = Number(model.get("selected_voltage"));

            if (!Number.isFinite(selected)) {
                return;
            }

            // Ensure the selected voltage is synchronized.
            model.set("selected_voltage", selected);

            // Explicitly identify the action as an Apply event.
            model.set(
                "apply_revision",
                Number(model.get("apply_revision") || 0) + 1
            );

            model.save_changes();
            applyButton.textContent = "Applied!";

            setTimeout(() => {
                applyButton.textContent = "Apply Sensor Tuning";
            }, 1000);
        });

        numberInput.addEventListener("change", () => {
            commitSelection(numberInput.value);
        });

        const onDataChanged = () => {
            if (!dragging) {
                draw();
            }
        };

        const onSelectionChanged = () => {
            if (!dragging) {
                updateLineLocally(
                    model.get("selected_voltage")
                );
            }
        };

        model.on("change:voltages", onDataChanged);
        model.on("change:signal", onDataChanged);
        model.on("change:sensor_name", onDataChanged);
        model.on("change:selected_voltage", onSelectionChanged);

        draw();

        return () => {
            model.off("change:voltages", onDataChanged);
            model.off("change:signal", onDataChanged);
            model.off("change:sensor_name", onDataChanged);
            model.off(
                "change:selected_voltage",
                onSelectionChanged
            );
        };
    }

    export default { render };
    """

    _css = """
    .sensor-retuner {
        width: 100%;
        padding: 12px;
        border: 1px solid #8885;
        border-radius: 8px;
        box-sizing: border-box;
    }

    .sensor-header {
        display: flex;
        justify-content: space-between;
        align-items: center;
        margin-bottom: 8px;
    }

    .sensor-voltage {
        color: #ef4444;
        font-weight: 600;
    }

    .sensor-footer {
        display: flex;
        align-items: center;
        gap: 12px;
        margin-top: 8px;
    }

    .sensor-footer button {
        padding: 7px 14px;
        border-radius: 5px;
        border: 1px solid #8885;
        background: #2563eb;
        color: white;
        cursor: pointer;
    }

    .sensor-footer input {
        width: 110px;
        padding: 6px;
        border: 1px solid #8885;
        border-radius: 4px;
        background: transparent;
        color: inherit;
    }

    .sensor-gradient-panel {
        display: flex;
        flex-wrap: wrap;
        justify-content: space-between;
        gap: 12px;

        margin-top: 8px;
        padding: 10px 12px;

        border-radius: 6px;
        background: rgba(59, 130, 246, 0.08);

        font-size: 13px;
        font-weight: 500;
    }

    .sensor-gradient-panel span:nth-child(2) {
        color: #2563eb;
        font-weight: 700;
    }

    .sensor-gradient-panel span:nth-child(3) {
        opacity: 0.75;
    }
    """
