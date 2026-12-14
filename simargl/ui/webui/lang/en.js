I18N.en = {
  // header, scope
  tagline: 'task-to-code search over the task history',
  tab_search: 'Search', tab_rrf: 'RRF', tab_retrieve: 'Retrieve', tab_blackhole: 'Blackholes', tab_index: 'Index',
  tab_status: 'Status', tab_export: 'Export', 
  store_title: 'Store: a .simargl folder of a project', project_title: 'Index inside the store (and the model it was built with)',
  theme_title: 'Theme — the same themes as vyrii, alkonost, gamayun and svitovyd', lang_title: 'Language',
  refresh_title: 'Look for stores again', theme_auto: 'Simargl (auto)',
  select_store: 'Select store…', select_index: 'Select index…',
  scope_choose: 'Choose a store and an index above.',
  scope_none: 'No index yet — build one on the Index page, or start simargl in a project folder (the UI looks under {dir}). The dataset is gathered by mokosh: mokosh ui.',
  scope_on: 'Store <b>{name}</b> — {store}', scope_index: 'index <b>{p}</b> · {m} · {d} dims · {what}',
  has_units: 'tasks', has_files: 'code',
  choose_store_first: 'choose a store first', choose_index_first: 'choose an index first',
  searching: 'searching… (the first search loads the model or asks Ollama)', computing: 'computing…', loading: 'loading…',
  none: 'nothing', show: 'Show', copy: 'Copy', copied: 'copied', starting: 'starting…', job_done: '— done',

  // search
  query_ph: 'Paste a task: title and description…',
  mode: 'mode', mode_task: 'task — similar past tasks', mode_file: 'file — code chunks', mode_aggr: 'aggr — tasks + code',
  mode_refine: 'refine — tasks, then code', sort: 'sort', sort_rank: 'rank — best similarity', sort_freq: 'freq — how many similar tasks',
  top_n: 'files', top_n_title: 'how many files to return', top_k: 'similar tasks', top_k_title: 'how many similar past tasks vote for files',
  top_m: 'modules', top_m_title: 'how many modules to return',
  score_blend: 'score blend', blend_title: '1 = similarity only; lower mixes in how often a file was changed',
  coverage_penalty: 'coverage penalty', penalty_title: 'push down files that answer too many queries (needs coverage scores — Blackholes page)',
  refine_k: 'refine: tasks', refine_m: 'refine: modules', include_diff: 'with diffs', exclude_bh: 'skip blackholes',
  search_btn: 'Search', search_status: '{ms} ms · {f} files · {u} similar tasks',
  h_files: 'Files', h_modules: 'Modules', h_units: 'Similar past tasks', h_sources: 'Sources',
  h_answer_map: 'The answer as a map',
  answer_map_note: 'Similar past tasks (circles, larger = more similar) and the files they changed (squares). A file many of them changed is where the answer converges; the files simargl returned are coloured.',
  lg_task: 'similar task', lg_file_found: 'file in the answer', lg_file_other: 'file the tasks changed', lg_size_map: 'size = similarity (task), how many tasks changed it (file)',
  lone_tasks: 'similar tasks that share no file with the others',
  tip_file_tasks: 'changed by {n} of these tasks', tip_found: 'in the answer',
  changed_files: '{n} files changed', diff: 'diff',
  search_guide_t: 'How the search works',
  search_guide_1: 'The task text is turned into a vector by the index\'s own model and compared with the vectors of past tasks (<b>task</b>) or of code chunks (<b>file</b>). In task mode the most similar past tasks vote for the files they changed: <b>rank</b> trusts the most similar ones, <b>freq</b> counts how many similar tasks changed a file. <b>aggr</b> mixes both; <b>refine</b> finds the modules through tasks first and then searches the code inside them.',
  search_guide_2: 'Modules are the first folders of the paths, scored by their files. <b>Blackholes</b> are files that come up for almost any query (huge config files, generated code); they can be skipped or pushed down. A search always uses the model the index was built with.',

  // rrf
  rrf_sources: 'Sources (mode : index)', rrf_k_title: 'the k of reciprocal rank fusion: score = Σ 1 / (k + rank)',
  no_sources: 'This store has no index yet.',
  rrf_help: 'Runs one search per source and merges them by rank position — <b>reciprocal rank fusion</b>: raw scores are dropped, so indexes built with different models can be merged. A file found by several sources rises.',

  // retrieve
  top_n_chunks: 'chunks', source_dir: 'source folder (optional)', source_dir_ph: 'where the code is now, to read the current text',
  retrieve_btn: 'Retrieve', chars_n: '{n} characters',
  retrieve_help: 'Text ready to paste into an LLM\'s context: the most relevant code chunks (file mode) or past tasks (task mode), with their paths. With a source folder the current text of the files is read instead of the indexed one.',

  // blackholes
  bh_method: 'method', bh_centroid: 'centroid — close to the centre of everything', bh_coverage: 'coverage — answers too many random queries',
  bh_float: 'coverage scores — re-rank, mark nothing', bh_threshold: 'threshold', bh_queries: 'test queries',
  bh_detect: 'Detect', bh_list: 'List marked', bh_marked: 'Marked files ({n})',
  bh_help: 'A <b>blackhole</b> is a file whose vectors sit near everything, so it shows up for almost any task. <b>Centroid</b> marks files close to the centre of the whole index; <b>coverage</b> asks random queries and marks files that answer more than the threshold share; <b>coverage scores</b> only stores a score per file for the coverage penalty.',

  // index
  models_t: 'Embedding models', pull_title: 'an ollama:// model to pull into Ollama (ollama://name or ollama://name@host)',
  pull_btn: 'Pull into Ollama', host_ph: 'another Ollama host, e.g. panteon.local', refresh_models: 'Look again',
  model_default: 'New indexes use {m} unless another model is chosen.',
  torch_yes: 'torch is installed: local models {list} run here, fast for indexing many tasks.',
  torch_no: 'torch is not installed: local models need <code>pip install simargl[torch]</code>; Ollama models need nothing here.',
  ollama_batch: '{n} texts per request', ollama_none: 'no models, or not reachable',
  units_t: 'Index the task history', index_name: 'index name', db_path: 'task database (optional)',
  db_ph: 'default: the database of .mokosh/<name>/project.yaml', model: 'model', model_ph: 'default: ollama://granite-embedding:30m',
  units_mode: 'units', index_btn: 'Index',
  files_t: 'Index the code', source_folder: 'source folder', chunk_size: 'chunk size', full_rebuild: 'rebuild all',

  vacuum_btn: 'Vacuum the chosen index',
  index_help: 'An index remembers its model, and every search uses that model again — an index built with Ollama searches through Ollama, one built with a local model needs torch. Local models (<code>pip install simargl[torch]</code>) are usually faster for indexing tens of thousands of tasks; Ollama needs nothing on this device and can run on another machine (<code>ollama://granite-embedding:30m@host</code>). <b>Ingest</b> runs mokosh: commits of the repository and the tasks of the tracker into the database. <b>Vacuum</b> drops the vectors of deleted files.',

  // status
  st_index: 'Index {p}', st_store: 'Store', download_zip: 'download the index (zip)',

  // settings
  tab_settings: "Settings",
  set_ollama_t: "Ollama",
  set_ollama_url: "Ollama URL",
  set_ollama_ph: "empty = this machine, 127.0.0.1:11434",
  save: "Save",
  set_ok: "Ollama answers at {h} ({n} models)",
  set_unreachable: "no Ollama answers at {h} — set its address here, or run with --host",
  set_help: "Where simargl's own Ollama is, for indexing and searching with an <code>ollama://</code> model, and the model a new index is built with. Empty = Ollama on this machine (<code>127.0.0.1:11434</code>) and the built-in default model. Kept in <code>~/.simargl/config.json</code> (<code>ollama_host</code>, <code>model</code>), simargl's alone — boyan and magura do not read it. On the command line <code>--host</code> and <code>--model</code> win over it; a host written in a model key (<code>ollama://name@host</code>) is used when no address is set. A search always uses the model its index was built with. Port 11434 when the address names none.",
  set_model: "model of new indexes",
  set_model_ph: "empty = the built-in default",
  set_no_model: "Ollama at {h} has no model {m} — pull it on the Index tab, or choose another model here / --model",
};
