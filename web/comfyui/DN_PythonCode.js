import { app } from "../../scripts/app.js";

let EXTENSION_NAME, MESSAGE_ROUTE, chainCallback, fetchSend;

const utilsReady = (async () => {
    const constants = await fetch("/dadosConstants").then(r => r.json());
    EXTENSION_NAME = constants.EXTENSION_NAME;
    MESSAGE_ROUTE = constants.MESSAGE_ROUTE;
    ({ chainCallback, fetchSend } = await import(`/extensions/${EXTENSION_NAME}/common/js/utils.js`));
})().catch(err => console.error("DN_PythonCode: failed to load utilities:", err));

class DN_PythonCodeUI {
    constructor(node) {
        this.node = node;
        this.snippets = {};
        this.previousSnippet = "None";
        this.codeWidget = this.node.widgets?.find(w => w.name === "python_code");

        this.snippetWidget = this.node.addWidget(
            "combo",
            "snippet",
            "None",
            (value) => this.onSnippetSelected(value),
            { values: ["None"] }
        );

        this.node.addWidget("button", "Save Snippet", null, () => this.onSaveClicked());
        this.node.addWidget("button", "Delete Snippet", null, () => this.onDeleteClicked());

        this.refreshSnippets();
    }

    async refreshSnippets() {
        const response = await fetchSend(MESSAGE_ROUTE, this.node.id, "dn_python_get_snippets");
        this.applySnippets(response.snippets || {});
    }

    applySnippets(snippets) {
        this.snippets = snippets;
        const names = ["None", ...Object.keys(snippets).sort((a, b) => a.localeCompare(b))];
        this.snippetWidget.options.values = names;

        if (!names.includes(this.snippetWidget.value)) {
            this.snippetWidget.value = "None";
        }
        this.previousSnippet = this.snippetWidget.value;
        this.node.setDirtyCanvas(true);
    }

    onSnippetSelected(selected) {
        if (selected === "None") {
            this.previousSnippet = "None";
            return;
        }

        const snippetCode = this.snippets[selected];
        if (snippetCode === undefined) {
            this.snippetWidget.value = this.previousSnippet;
            return;
        }

        const currentCode = (this.codeWidget?.value || "").trim();
        if (currentCode !== "" && currentCode !== snippetCode.trim()) {
            const confirmed = window.confirm(`Replace current code with snippet "${selected}"?`);
            if (!confirmed) {
                this.snippetWidget.value = this.previousSnippet;
                this.node.setDirtyCanvas(true);
                return;
            }
        }

        if (this.codeWidget) {
            this.codeWidget.value = snippetCode;
        }
        this.previousSnippet = selected;
        this.node.setDirtyCanvas(true);
    }

    syncAllNodes(snippets) {
        for (const n of app.graph?._nodes || []) {
            n.pythonCodeUI?.applySnippets(snippets);
        }
    }

    async onSaveClicked() {
        const code = this.codeWidget?.value ?? "";
        let name = this.snippetWidget.value;

        if (name === "None") {
            const input = window.prompt("New snippet name:");
            if (!input || !input.trim() || input.trim() === "None") {
                return;
            }
            name = input.trim();
            if (name in this.snippets && !window.confirm(`Snippet "${name}" already exists. Overwrite?`)) {
                return;
            }
        }

        const response = await fetchSend(MESSAGE_ROUTE, this.node.id, "dn_python_save_snippet", { name, code });
        if (response?.snippets) {
            this.snippetWidget.value = name;
            this.syncAllNodes(response.snippets);
        }
    }

    async onDeleteClicked() {
        const name = this.snippetWidget.value;
        if (name === "None") return;

        if (!window.confirm(`Delete snippet "${name}"?`)) return;

        const response = await fetchSend(MESSAGE_ROUTE, this.node.id, "dn_python_delete_snippet", { name });
        if (response?.snippets) {
            this.snippetWidget.value = "None";
            this.syncAllNodes(response.snippets);
        }
    }
}


app.registerExtension({
    name: "DN_PythonCode",
    async beforeRegisterNodeDef(nodeType, nodeData) {
        if (nodeData.name !== "DN_PythonCode") return;

        await utilsReady;
        chainCallback(nodeType.prototype, "onNodeCreated", function () {
            this.pythonCodeUI = new DN_PythonCodeUI(this);
        });
    },
});