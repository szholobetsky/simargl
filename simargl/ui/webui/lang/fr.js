I18N.fr = {
  // header, scope
  tagline: 'trouver le code d\'une tâche dans l\'historique des tâches',
  tab_search: 'Recherche', tab_rrf: 'RRF', tab_retrieve: 'Contexte', tab_blackhole: 'Trous noirs', tab_index: 'Index',
  tab_status: 'État', tab_export: 'Export', 
  store_title: 'Stockage : un dossier .simargl d\'un projet', project_title: 'Index du stockage (et le modèle avec lequel il a été construit)',
  theme_title: 'Thème — les mêmes thèmes que vyrii, alkonost, gamayun et svitovyd', lang_title: 'Langue',
  refresh_title: 'Rechercher à nouveau les stockages', theme_auto: 'Simargl (auto)',
  select_store: 'Choisir un stockage…', select_index: 'Choisir un index…',
  scope_choose: 'Choisissez un stockage et un index ci-dessus.',
  scope_none: 'Pas encore d’index — construisez-en un sur la page Index, ou lancez simargl dans un dossier de projet (l’UI cherche sous {dir}). Le jeu de données est rassemblé par mokosh : mokosh ui.',
  scope_on: 'Stockage <b>{name}</b> — {store}', scope_index: 'index <b>{p}</b> · {m} · {d} dimensions · {what}',
  has_units: 'tâches', has_files: 'code',
  choose_store_first: 'choisissez d\'abord un stockage', choose_index_first: 'choisissez d\'abord un index',
  searching: 'recherche… (la première recherche charge le modèle ou interroge Ollama)', computing: 'calcul…', loading: 'chargement…',
  none: 'rien', show: 'Afficher', copy: 'Copier', copied: 'copié', starting: 'démarrage…', job_done: '— terminé',

  // search
  query_ph: 'Collez une tâche : titre et description…',
  mode: 'mode', mode_task: 'task — tâches passées similaires', mode_file: 'file — extraits de code', mode_aggr: 'aggr — tâches + code',
  mode_refine: 'refine — tâches, puis code', sort: 'tri', sort_rank: 'rank — meilleure similarité', sort_freq: 'freq — combien de tâches similaires',
  top_n: 'fichiers', top_n_title: 'combien de fichiers renvoyer', top_k: 'tâches similaires', top_k_title: 'combien de tâches passées similaires votent pour les fichiers',
  top_m: 'modules', top_m_title: 'combien de modules renvoyer',
  score_blend: 'mélange du score', blend_title: '1 = similarité seule ; plus bas, on mêle la fréquence de modification d\'un fichier',
  coverage_penalty: 'pénalité de couverture', penalty_title: 'faire descendre les fichiers qui répondent à trop de requêtes (nécessite les scores de couverture — page Trous noirs)',
  refine_k: 'refine : tâches', refine_m: 'refine : modules', include_diff: 'avec les diffs', exclude_bh: 'ignorer les trous noirs',
  search_btn: 'Rechercher', search_status: '{ms} ms · {f} fichiers · {u} tâches similaires',
  h_files: 'Fichiers', h_modules: 'Modules', h_units: 'Tâches passées similaires', h_sources: 'Sources',
  h_answer_map: 'La réponse sous forme de carte',
  answer_map_note: 'Les tâches passées similaires (cercles, plus grands = plus similaires) et les fichiers qu\'elles ont modifiés (carrés). Un fichier modifié par beaucoup d\'entre elles est l\'endroit où la réponse converge ; les fichiers renvoyés par simargl sont colorés.',
  lg_task: 'tâche similaire', lg_file_found: 'fichier dans la réponse', lg_file_other: 'fichier modifié par les tâches', lg_size_map: 'taille = similarité (tâche), nombre de tâches qui l\'ont modifié (fichier)',
  lone_tasks: 'tâches similaires sans fichier commun avec les autres',
  tip_file_tasks: 'modifié par {n} de ces tâches', tip_found: 'dans la réponse',
  changed_files: '{n} fichiers modifiés', diff: 'diff',
  search_guide_t: 'Comment fonctionne la recherche',
  search_guide_1: 'Le texte de la tâche est transformé en vecteur par le modèle propre à l\'index et comparé aux vecteurs des tâches passées (<b>task</b>) ou des extraits de code (<b>file</b>). En mode task, les tâches passées les plus similaires votent pour les fichiers qu\'elles ont modifiés : <b>rank</b> fait confiance aux plus similaires, <b>freq</b> compte combien de tâches similaires ont modifié un fichier. <b>aggr</b> mêle les deux ; <b>refine</b> trouve d\'abord les modules par les tâches, puis cherche dans leur code.',
  search_guide_2: 'Les modules sont les premiers dossiers des chemins, notés d\'après leurs fichiers. Les <b>trous noirs</b> sont des fichiers qui sortent pour presque n\'importe quelle requête (énormes fichiers de configuration, code généré) ; on peut les ignorer ou les faire descendre. Une recherche utilise toujours le modèle avec lequel l\'index a été construit.',

  // rrf
  rrf_sources: 'Sources (mode : index)', rrf_k_title: 'le k de la fusion par rang réciproque : score = Σ 1 / (k + rang)',
  no_sources: 'Ce stockage n\'a pas encore d\'index.',
  rrf_help: 'Lance une recherche par source et les fusionne par position de rang — <b>reciprocal rank fusion</b> : les scores bruts sont écartés, donc des index construits avec des modèles différents peuvent être fusionnés. Un fichier trouvé par plusieurs sources monte.',

  // retrieve
  top_n_chunks: 'extraits', source_dir: 'dossier source (facultatif)', source_dir_ph: 'où se trouve le code maintenant, pour lire son texte actuel',
  retrieve_btn: 'Récupérer', chars_n: '{n} caractères',
  retrieve_help: 'Du texte prêt à coller dans le contexte d\'un LLM : les extraits de code les plus pertinents (mode file) ou les tâches passées (mode task), avec leurs chemins. Avec un dossier source, le texte actuel des fichiers est lu à la place du texte indexé.',

  // blackholes
  bh_method: 'méthode', bh_centroid: 'centroid — proche du centre de tout', bh_coverage: 'coverage — répond à trop de requêtes aléatoires',
  bh_float: 'scores de couverture — reclasser, ne rien marquer', bh_threshold: 'seuil', bh_queries: 'requêtes de test',
  bh_detect: 'Détecter', bh_list: 'Lister les marqués', bh_marked: 'Fichiers marqués ({n})',
  bh_help: 'Un <b>trou noir</b> est un fichier dont les vecteurs sont proches de tout, si bien qu\'il apparaît pour presque n\'importe quelle tâche. <b>Centroid</b> marque les fichiers proches du centre de tout l\'index ; <b>coverage</b> pose des requêtes aléatoires et marque les fichiers qui répondent à une part supérieure au seuil ; les <b>scores de couverture</b> ne stockent qu\'un score par fichier pour la pénalité de couverture.',

  // index
  models_t: 'Modèles d\'embedding', pull_title: 'un modèle ollama:// à télécharger dans Ollama (ollama://nom ou ollama://nom@hôte)',
  pull_btn: 'Télécharger dans Ollama', host_ph: 'un autre hôte Ollama, p. ex. panteon.local', refresh_models: 'Vérifier à nouveau',
  model_default: 'Les nouveaux index utilisent {m}, sauf si un autre modèle est choisi.',
  torch_yes: 'torch est installé : les modèles locaux {list} tournent ici, rapides pour indexer beaucoup de tâches.',
  torch_no: 'torch n\'est pas installé : les modèles locaux nécessitent <code>pip install simargl[torch]</code> ; les modèles Ollama n\'ont besoin de rien ici.',
  ollama_batch: '{n} textes par requête', ollama_none: 'aucun modèle, ou injoignable',
  units_t: 'Indexer l\'historique des tâches', index_name: 'nom de l\'index', db_path: 'base de tâches (facultatif)',
  db_ph: 'par défaut : la base de .mokosh/<name>/project.yaml', model: 'modèle', model_ph: 'par défaut : ollama://granite-embedding:30m',
  units_mode: 'unités', index_btn: 'Indexer',
  files_t: 'Indexer le code', source_folder: 'dossier source', chunk_size: 'taille d\'extrait', full_rebuild: 'tout reconstruire',

  vacuum_btn: 'Compacter l\'index choisi',
  index_help: 'Un index retient son modèle, et chaque recherche réutilise ce modèle — un index construit avec Ollama cherche via Ollama, un index construit avec un modèle local a besoin de torch. Les modèles locaux (<code>pip install simargl[torch]</code>) sont en général plus rapides pour indexer des dizaines de milliers de tâches ; Ollama n\'a besoin de rien sur cet appareil et peut tourner sur une autre machine (<code>ollama://granite-embedding:30m@hôte</code>). <b>Rassembler</b> lance mokosh : les commits du dépôt et les tâches du gestionnaire dans la base. <b>Compacter</b> supprime les vecteurs des fichiers supprimés.',

  // status
  st_index: 'Index {p}', st_store: 'Stockage', download_zip: 'télécharger l\'index (zip)',

  // settings
  tab_settings: "Réglages",
  set_ollama_t: "Ollama",
  set_ollama_url: "URL d’Ollama",
  set_ollama_ph: "vide = cette machine, 127.0.0.1:11434",
  save: "Enregistrer",
  set_ok: "Ollama répond à {h} ({n} modèles)",
  set_unreachable: "aucun Ollama ne répond à {h} — indiquez son adresse ici ou lancez avec --host",
  set_help: "Où se trouve l’Ollama de simargl, pour indexer et chercher avec un modèle <code>ollama://</code>, et avec quel modèle un nouvel index est construit. Vide = Ollama sur cette machine (<code>127.0.0.1:11434</code>) et le modèle par défaut. Gardé dans <code>~/.simargl/config.json</code> (<code>ollama_host</code>, <code>model</code>), propre à simargl — boyan et magura ne le lisent pas. En ligne de commande, <code>--host</code> et <code>--model</code> l’emportent ; un hôte écrit dans la clé du modèle (<code>ollama://name@host</code>) sert si aucune adresse n’est donnée. Une recherche utilise toujours le modèle de son index. Sans port : 11434.",
  set_model: "modèle des nouveaux index",
  set_model_ph: "vide = celui par défaut",
  set_no_model: "l’Ollama de {h} n’a pas le modèle {m} — téléchargez-le dans l’onglet Index ou choisissez-en un autre ici / --model",
};
