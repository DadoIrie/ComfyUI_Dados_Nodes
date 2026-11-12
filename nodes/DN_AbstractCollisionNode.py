from pathlib import Path
import numpy as np
import folder_paths
from comfy_api.latest import io

from sentence_transformers import SentenceTransformer
from huggingface_hub import snapshot_download

class DN_AbstractCollisionNode(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="DN_AbstractCollisionNode",
            display_name="Abstract Collision",
            category="Dado's Nodes/Utils",
            description=(
                "Draws unrelated words from a sentence-transformer vocabulary, finds bridge words between them "
                "(pushed toward the theme and away from cliche words), and builds an "
                "instruction for an LLM to write an abstract visual concept sentence."
            ),
            inputs=[
                io.String.Input(
                    "theme",
                    default="surrender",
                    tooltip="Underlying theme. Steers the bridge words; the LLM must convey it without writing the word.",
                ),
                io.String.Input(
                    "banned_words",
                    multiline=True,
                    default=(
                        "ethereal, cosmic, celestial, eternal, whisper, dance, tapestry, symphony, "
                        "journey, golden, glow, dreamy, passion, seductive, alluring, sensual, "
                        "breath, exhale, gasp, shiver, tremble"
                    ),
                    tooltip="Comma separated. Forbidden in the LLM output and subtracted from the bridge search.",
                ),
                io.String.Input(
                    "instruction_template",
                    multiline=True,
                    default=(
                        "Write one sentence of under 25 words describing an abstract visual "
                        "in which [seeds] collide. Use [bridge] only as hints for what "
                        "connects them. Convey the theme '[theme]' through what is physically "
                        "shown, never by writing the word itself. "
                        "Never use any of these words in your output: [banned]. "
                        "No colors, no people, no named objects. "
                        "Output only the sentence."
                    ),
                    tooltip="Available templates: \n[seeds] - The random words\n[bridge] - The connecting mathematical words\n[theme] - The provided theme\n[banned] - The complete list of forbidden words.",
                ),
                io.Int.Input(
                    "seeds_amount",
                    default=2,
                    min=1,
                    max=10,
                    step=1,
                    tooltip="Number of random seed words to select for the collision.",
                ),
                io.Int.Input(
                    "bridges_amount",
                    default=2,
                    min=1,
                    max=10,
                    step=1,
                    tooltip="Number of bridge words to select.",
                ),
                io.Float.Input(
                    "max_similarity",
                    default=0.50,
                    min=-0.2,
                    max=1.0,
                    step=0.01,
                    tooltip="Seed pair must score below this cosine similarity. Lower = more unrelated.",
                ),
                io.Boolean.Input(
                    "ban_seeds",
                    default=True,
                    tooltip="Add the randomly selected seed words to the banned list in the final instruction.",
                ),
                io.Boolean.Input(
                    "ban_bridge",
                    default=True,
                    tooltip="Add the calculated bridge words to the banned list in the final instruction.",
                ),
                io.Float.Input(
                    "theme_weight",
                    default=0.5,
                    min=-10.0,
                    max=10.0,
                    step=0.1,
                    tooltip="Multiplier for the theme vector. Higher pushes harder toward the theme. Negative pushes away.",
                ),
                io.Float.Input(
                    "cliche_weight",
                    default=0.5,
                    min=-10.0,
                    max=10.0,
                    step=0.1,
                    tooltip="Multiplier for the banned/cliche vector. Higher pushes harder away from cliches. Negative pulls toward them.",
                ),
                io.Int.Input(
                    "vocab_start",
                    default=3000,
                    min=0,
                    max=30522,
                    tooltip="Skips the N most frequent tokens. 0-100: special control tokens ([CLS], [MASK], [PAD]). 100-10k: full words ordered by frequency (grammar words first, then common nouns/verbs). 10k+: mostly subword fragments (## prefixes) which are filtered out by the isalpha check. Raise this to exclude basic vocabulary.",
                ),
                io.Int.Input(
                    "vocab_end",
                    default=30000,
                    min=1,
                    max=30522,
                    tooltip="Ignores tokens rarer than this rank. The BERT WordPiece vocabulary has exactly 30,522 tokens. Because subword fragments (##) are filtered out by the isalpha check, the usable full-word pool ends well before this hard limit. Lower this to keep seeds recognizable.",
                ),
                io.Boolean.Input(
                    "nouns_only",
                    default=True,
                    tooltip="Filter the pool to WordNet nouns (requires nltk).",
                ),
                io.Boolean.Input(
                    "physical_only",
                    default=True,
                    tooltip="Filter the pool to nouns that represent physical entities (objects, places, people) and remove abstract concepts or ideas.",
                ),
                io.Combo.Input(
                    "plurality",
                    options=["any", "singular", "plural"],
                    default="singular",
                    tooltip="Filter based on plurality.",
                ),
                io.Int.Input(
                    "seed",
                    default=0,
                    min=0,
                    max=0xFFFFFFFFFFFFFFFF,
                    control_after_generate=True,
                    tooltip="Seed for deterministic selection",
                ),
                io.Boolean.Input(
                    "unload_after_run",
                    default=True,
                    tooltip="Unload the embedding model and clear VRAM after execution.",
                ),
            ],
            outputs=[
                io.String.Output(display_name="seeds"),
                io.String.Output(display_name="bridge"),
                io.String.Output(display_name="theme"),
                io.String.Output(display_name="llm_instruction"),
            ],
        )

    @classmethod
    def execute(cls, theme, banned_words, instruction_template, seeds_amount, bridges_amount, 
                max_similarity, ban_seeds, ban_bridge, theme_weight, cliche_weight, 
                vocab_start, vocab_end, nouns_only, physical_only, plurality, seed, unload_after_run):

        model_dir = Path(folder_paths.get_folder_paths("embeddings")[0]) / "BAAI" / "bge-large-en-v1.5"
        model_dir.mkdir(parents=True, exist_ok=True)
        
        if not (model_dir / "model.safetensors").exists():
            print("[Abstract Collision] Model not found locally. Downloading BAAI/bge-large-en-v1.5...")
            
            snapshot_download(
                repo_id="BAAI/bge-large-en-v1.5",
                local_dir=str(model_dir),
                allow_patterns=["*.json", "*.txt", "*.safetensors"],
            )
                
            print("[Abstract Collision] Download complete.")
            
        print("[Abstract Collision] Loading embedding model into memory...")
        model = SentenceTransformer(str(model_dir))
        print("[Abstract Collision] Model loaded successfully.")
        
        vocab_file = model_dir / "vocab.txt"
        with open(vocab_file, "r", encoding="utf-8") as f:
            vocab = [line.strip() for line in f]
            
        words = [w for w in vocab[vocab_start:vocab_end] if w.isalpha() and len(w) > 3 and w.islower()]
        
        if nouns_only or physical_only or plurality != "any":
            from nltk.corpus import wordnet as wn
            try:
                wn.synsets("test")
            except LookupError:
                import nltk
                nltk.download("wordnet", quiet=True)

            if nouns_only:
                words = [w for w in words if wn.synsets(w, pos="n")]
                
            if physical_only:
                physical_words = []
                for w in words:
                    is_physical = False
                    for synset in wn.synsets(w, pos="n"):
                        for path in synset.hypernym_paths():
                            if any(h.name() == 'physical_entity.n.01' for h in path):
                                is_physical = True
                                break
                        if is_physical:
                            break
                    if is_physical:
                        physical_words.append(w)
                words = physical_words
                
            if plurality == "singular":
                words = [w for w in words if wn.morphy(w, wn.NOUN) == w]
            elif plurality == "plural":
                words = [w for w in words if wn.morphy(w, wn.NOUN) != w]
            
        if len(words) < 2:
            raise ValueError("Word pool is too small after filtering. Adjust vocab_start/vocab_end or disable filters.")
            
        banned = [w.strip().lower() for w in banned_words.replace("\n", ",").split(",") if w.strip()]
        theme_words = theme.lower().replace(",", " ").split()
        
        words = [w for w in words if w not in theme_words]
        
        embeddings = model.encode(words, batch_size=256, convert_to_numpy=True, show_progress_bar=False)
        norm_emb = embeddings / np.linalg.norm(embeddings, axis=1, keepdims=True)
        
        n = len(words)
        start_idx = (seed * 7919) % n
        seeds = [words[seed % n]]
        seed_idx = [seed % n]
        
        for step in range(n):
            if len(seeds) >= seeds_amount:
                break
            idx = (start_idx + step) % n
            if idx in seed_idx:
                continue
            
            is_unrelated = True
            for s_idx in seed_idx:
                sim = np.dot(norm_emb[s_idx], norm_emb[idx])
                if sim >= max_similarity:
                    is_unrelated = False
                    break
                    
            if is_unrelated:
                seeds.append(words[idx])
                seed_idx.append(idx)
                
        mid = np.mean(norm_emb[seed_idx], axis=0)
        
        theme_emb = model.encode(theme, convert_to_numpy=True, show_progress_bar=False)
        theme_v = theme_emb / np.linalg.norm(theme_emb)
        
        if banned:
            banned_emb = model.encode(banned, batch_size=256, convert_to_numpy=True, show_progress_bar=False)
            banned_norm = banned_emb / np.linalg.norm(banned_emb, axis=1, keepdims=True)
            cliche_v = np.mean(banned_norm, axis=0)
        else:
            cliche_v = np.zeros_like(mid)
            
        mid = mid + theme_weight * theme_v - cliche_weight * cliche_v
        mid = mid / np.linalg.norm(mid)
        
        sims = np.dot(norm_emb, mid)
        top_indices = np.argsort(sims)[::-1]
        
        candidates = []
        for idx in top_indices:
            if len(candidates) >= 25:
                break
            if idx in seed_idx:
                continue
            w = words[idx]
            if w in banned:
                continue
            candidates.append(w)
            
        bridge = []
        m = len(candidates)
        if m > 0:
            for k in range(min(bridges_amount, m)):
                idx = (seed + k * 7919) % m
                while candidates[idx] in bridge:
                    idx = (idx + 1) % m
                bridge.append(candidates[idx])
                
        never_use_list = theme_words + banned
        if ban_seeds:
            never_use_list.extend(seeds)
        if ban_bridge:
            never_use_list.extend(bridge)
            
        never_use = ", ".join(dict.fromkeys(never_use_list))
        hints = ", ".join(bridge) if bridge else "none"
        seeds_str = " and ".join(seeds)
        
        instruction = instruction_template
        instruction = instruction.replace("[seeds]", seeds_str)
        instruction = instruction.replace("[bridge]", hints)
        instruction = instruction.replace("[theme]", theme)
        instruction = instruction.replace("[banned]", never_use)

        if unload_after_run:
            print("[Abstract Collision] Unloading embedding model...")
            del model

        return io.NodeOutput(seeds_str, hints, theme, instruction)

    @classmethod
    def fingerprint_inputs(cls, **kwargs):
        return kwargs["seed"]