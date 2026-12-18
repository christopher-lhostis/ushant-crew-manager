# SPEC — Ushant Open Sea Crew Manager
# Fichier de spécification fonctionnelle et technique

Version du document : 1.2 — Décembre 2026 (import Google Form UOS 2026 validé sur fichier réel : 65 réponses, 28 bénévoles avec disponibilités montage/démontage reconnues)
Application cible : `index.html` (branche `main` de ce dépôt)
Édition : Ushant Open Sea 2026, 28–30 août, île d'Ouessant. Effectif attendu : 60 à 100 bénévoles.

---

## Table des matières

1. Présentation générale
2. Utilisateurs et cas d'usage
3. Architecture technique
4. Modèle de données
5. Interface : les 6 onglets
6. Règles métier et algorithme de dispatch
7. Import : pipeline détaillé
8. Synchronisation d'équipe : protocole
9. Formats d'export
10. Déroulé d'une édition (workflow orga)
11. Procédures d'exploitation et dépannage
12. Sécurité et confidentialité
13. Limites connues et feuille de route
14. Glossaire

---

## 1. Présentation générale

**Objet.** Crew Manager remplace le tableur Excel utilisé jusqu'ici pour répartir les bénévoles du festival. Il centralise la liste des bénévoles, leurs disponibilités, le paramétrage des postes, et produit automatiquement le planning en respectant les contraintes de chacun.

**Principe de conception.** L'application entière tient dans **un seul fichier `index.html`** : HTML, CSS et JavaScript embarqués, aucune dépendance externe (pas de CDN, pas de bibliothèque, pas de serveur). Conséquences :

- elle fonctionne en double-clic local, hébergée sur GitHub Pages, ou depuis un smartphone ;
- elle peut être versionnée dans ce dépôt Git comme n'importe quel code ;
- la lecture des fichiers Excel est réimplémentée nativement dans le navigateur (voir §7.4).

**Persistance.** Trois niveaux :

| Niveau | Support | Activation |
|---|---|---|
| Local | `localStorage` du navigateur (clé `uos-crew-manager-v2`) | toujours actif, sauvegarde à chaque modification |
| Équipe | Firebase Realtime Database (nœud `state.json`) | onglet « Synchro équipe », optionnel |
| Archive | export/import `uos-crew-sauvegarde.json` | onglet « Postes & créneaux » |

## 2. Utilisateurs et cas d'usage

| Rôle | Usage de l'application |
|---|---|
| Coordinateur bénévoles | importe les inscriptions, lance le dispatch, ajuste le planning, surveille le tableau de bord |
| Responsable de pôle (buvette, bar, sécurité…) | complète les affectations de son poste, vérifie la couverture de ses créneaux |
| Toute l'équipe orga | consulte le planning, imprime les grilles par jour, exporte les fiches |
| Bénévole (indirect) | remplit le Google Form ; reçoit ensuite sa fiche d'affectation exportée par l'orga |

L'application n'a pas d'authentification : toute personne en possession du lien peut consulter et modifier. Le cloisonnement passe par le partage du lien et les règles de sécurité de la base (§12).

## 3. Architecture technique

Fichier unique organisé en modules logiques (commentaires de section dans le code) :

| Section | Contenu |
|---|---|
| `ÉTAT` | état applicatif, persistance `localStorage`, utilitaires (`uid`, `esc`, `flash`) |
| `NAVIGATION` | routage par onglets et rendu global (`switchTab`, `render`) |
| `HELPERS MÉTIER` | fonctions de requête sur le modèle : `volName`, `shiftsOf`, `assignedIn`, `isAvailable`, `worksThatDay`, `slotDemand`, `slotCount`, `coverage`, `understaffed` |
| `DISPATCH AUTOMATIQUE` | `autoAssign` (algorithme §6.2), `clearAssignments` |
| VUES | une fonction `viewXxx` par onglet, retournant du HTML ; composants réutilisables (`kpi`, `eligibleOptions`) |
| `POSTES & CRÉNEAUX` | CRUD paramétrage + sauvegarde/restauration JSON (`exportAll`, `importAll`) |
| `CSV / IMPORT` | `parseCSV`, détection d'en-têtes (`detectHeader`), détection de mapping par le contenu (`inferMapping`), parsing des disponibilités (`parseAvailText`, `truthy`), reconnaissance des postes par jetons (`splitPostTokens`, `matchPostTokens`), lecture `.xlsx` native (`zipEntries`, `inflateEntry`, `importSheet`) |
| `DONNÉES DE DÉMONSTRATION` | `demoData` : 80 bénévoles fictifs pour tests et formations |
| `EXPORTS` | `exportVols`, `exportPlanning`, `exportVolSchedule`, `download` (UTF-8 BOM) |
| `SYNCHRONISATION` | `syncPush`, `syncStart`, `startStream`, `handleRemote`, `applyRemote` (§8) |

**Rendu.** Chaque changement re-rend l'onglet courant (`render()`), l'interface est un HTML généré à partir de l'état : pas de framework, pas de virtual DOM. Les interactions passent par des attributs `onclick`/`onchange` inline.

**Compatibilité navigateurs.** Nécessite : `DecompressionStream` (Chrome 103+, Firefox 113+, Safari 16.4+) pour le `.xlsx`, `EventSource` pour la synchro temps réel. Sur navigateur plus ancien : CSV obligatoire et synchro par interrogation 6 s.

## 4. Modèle de données

État complet (objet unique, sérialisé en JSON) :

```json
{
  "days": [
    { "id": "d-j", "label": "Jeudi", "date": "27/08/2026", "kind": "Montage" }
  ],
  "slots": [
    { "id": "s-mat", "label": "Matin", "time": "08h – 13h" }
  ],
  "posts": [
    { "id": "p-buv", "name": "Buvette", "min": 3, "max": 5 }
  ],
  "volunteers": [
    {
      "id": "v-a1b2c3d",
      "first": "Anna", "last": "Morvan",
      "email": "", "phone": "06 12 34 56 78",
      "avail": ["d-j", "d-v", "d-s"],
      "prefs": ["p-buv"]
    }
  ],
  "assignments": [
    { "id": "a-x9y8z7k", "dayId": "d-v", "slotId": "s-soir", "postId": "p-buv", "volId": "v-a1b2c3d", "auto": true }
  ]
}
```

### Détail des champs

| Entité | Champ | Type | Contraintes / rôle |
|---|---|---|---|
| day | `id` | string | stable, généré (`uid('d')`) |
| day | `label` | string | nom court affiché (« Jeudi ») ; utilisé par le parsing des disponibilités |
| day | `date` | string | format libre « JJ/MM/AAAA » ; sert à reconnaître les dates dans les imports |
| day | `kind` | string | type de journée : Montage, Festival, Démontage (informatif) |
| slot | `id`, `label`, `time` | string | créneau quotidien, identique tous les jours |
| post | `min`, `max` | int ≥ 0 | effectif minimal (alerte en dessous) et maximal (objectif de remplissage) |
| volunteer | `first`, `last` | string | au moins l'un des deux requis |
| volunteer | `avail` | [dayId] | jours de disponibilité déclarés ; vide = non renseigné (signalé au tableau de bord, exclu du dispatch) |
| volunteer | `prefs` | [postId] | préférences de poste (priorités du dispatch, pastille distinctive dans le planning) |
| assignment | `auto` | bool | true si créée par le dispatch, false si saisie manuelle |

**Règle d'intégrité** : supprimer un jour, un créneau, un poste ou un bénévole supprime en cascade ses affectations. La couverture d'un créneau = somme des affectations du créneau ; le besoin minimal = somme des `min` des postes.

## 5. Interface : les 6 onglets

### 5.1 Tableau de bord
KPI (bénévoles inscrits, affectations, % de couverture, créneaux en sous-effectif), alerte si des bénévoles n'ont aucune disponibilité renseignée (indice d'un mapping d'import raté ou de bénévoles présents uniquement le week-end), tableau de couverture jour × créneau (effectif vs min–max), histogramme de charge, compteurs « disponibles sans affectation » et « sans disponibilité ».

### 5.2 Planning
Choix du jour (onglets avec compteur de personnes), puis grille **créneaux × postes**. Chaque cellule affiche les bénévoles affectés (pastilles ; contour bleu-vert si conforme à leur préférence de poste, ✕ pour retirer) et un sélecteur « + Ajouter » ne listant **que** les bénévoles disponibles ce jour et non déjà occupés ce jour-là. Cellules rouges si effectif < min, vertes si ≥ max. Bandeau d'alerte récapitulant les sous-effectifs du jour. Boutons : dispatch automatique, bascule de cible (min/max), vider le planning, imprimer le jour (feuille CSS `@media print`).

### 5.3 Bénévoles
Liste triée alphabétiquement : nom, pastilles de disponibilité par jour, badge de charge, email, préférences. Actions : modifier (modale : identité, disponibilités, préférences), supprimer (cascade), ajouter, exporter la liste, charger les données de démonstration.

### 5.4 Postes & créneaux
Édition du paramétrage : postes (nom, min, max), jours (label, date, type), créneaux (label, horaires), chacun ajoutable/supprimable. Zone « Données » : sauvegarde JSON complète, restauration, réinitialisation générale.

### 5.5 Import
Source : fichier (CSV ou `.xlsx`) ou texte collé. Après analyse : aperçu, mapping vérifiable colonne par colonne (avec mode « détection automatique » pour les postes souhaités), choix du mode de reconnaissance des disponibilités (colonne textuelle vs colonnes par jour), mode remplacer/ajouter, puis import. Conseils intégrés à l'écran (question Google Form « Cases à cocher », colonne téléphone en format Texte dans Excel).

### 5.6 Synchro équipe
État de la connexion, saisie URL Firebase + clé secrète, activation/désactivation, guide de mise en place pas à pas, explication de la règle de conflit.

## 6. Règles métier et algorithme de dispatch

### 6.1 Règles

- **R1 — Disponibilité** : affectation impossible hors des jours déclarés. En manuel, dérogation possible après confirmation explicite (l'app signale le conflit).
- **R2 — Un créneau par jour** : un bénévole n'occupe pas deux créneaux le même jour (même règle de dérogation en manuel).
- **R3 — Objectif de remplissage** : le dispatch vise `max` par défaut, ou `min` si la cible « effectif minimum » est choisie.
- **R4 — Préférences** : à charge égale, un bénévole ayant déclaré une préférence pour le poste est choisi en premier.
- **R5 — Équilibrage** : à préférence égale, on choisit le bénévole **le moins chargé** en nombre total de créneaux sur le festival.
- **R6 — Rareté d'abord** : les couples (jour, poste) comportant le moins de candidats éligibles sont remplis en premier, pour ne pas bloquer les postes critiques.
- **R7 — Signalisation** : tout créneau sous le `min` cumulé de ses postes est signalé (tableau de bord, bandeau planning, cellule rouge).

### 6.2 Pseudocode du dispatch automatique

```
autoAssign(cible ∈ {min, max}, repartirDeZero = oui):
  si repartirDeZero: affectations ← ∅
  charge[v] ← nombre d'affectations courantes de v
  besoins ← [(jour, créneau, poste, manquants = cible(poste) − déjàAffectés) …] pour tout manquants > 0
  trier besoins par (nombre de bénévoles éligibles croissant) puis par (max−min du poste croissant)   // R6
  pour chaque besoin dans l'ordre:
    tant que manquants > 0:
      candidats ← bénévoles v tels que:
            jour ∈ v.avail            // R1
        et  v ne travaille pas ce jour  // R2
      si candidats = ∅: sortir de la boucle
      v ← argmin( pénalité(v) = (−3 si v.pref contient le poste sinon 0) + charge[v] )   // R4 + R5
      créer affectation(jour, créneau, poste, v) ; charge[v] += 1 ; manquants −= 1
    si manquants > 0: ajouter (jour, créneau, poste) à la liste des non-pourvus
  afficher bilan (nombre d'affectations créées + non-pourvus éventuels)
```

Complexité : O(B × C) avec B ≤ 100 bénévoles et C ≤ quelques centaines de besoins : exécution instantanée. Le dispatch est **relançable** : il conserve les affectations manuelles existantes si l'option « repartir de zéro » est désactivée (par défaut il repart de zéro).

## 7. Import : pipeline détaillé

### 7.1 Lecture du fichier

Fichier ou texte collé → détection du séparateur (comparaison du nombre de `;` et de `,` sur la première ligne) → parsing CSV gérant les guillemets, guillemets doublés et retours ligne cités → suppression du BOM UTF-8 éventuel.

### 7.2 Détection des en-têtes et du mapping (`detectHeader`, `inferMapping`)

- La ligne d'en-tête est localisée automatiquement (première ligne contenant « prénom », « horodateur » ou « adresse e-mail ») et les éventuelles **lignes d'en-tête de continuation** (sous-questions sur plusieurs lignes) sont fusionnées, jusqu'à la première ligne de données (horodatage ISO, série Excel, email ou téléphone reconnu).
- Les en-têtes sont normalisés (minuscules, accents retirés) puis reconnus par mots-clés : prénom/first, nom/last/famille, mail/courriel, tel/phone/portable/gsm, colonnes-jours (jour de la semaine ou date du festival dans l'en-tête).

**Détection par le contenu (v1.2).** Les en-têtes seuls peuvent tromper (« Es-tu disponible avant/après le Festival ? » contient « disponible » mais contient des Oui/Non). La colonne des disponibilités est donc choisie en comptant, sur un échantillon de 60 lignes, les **jours réellement reconnus dans le contenu** de chaque colonne ; la colonne qui en mentionne le plus gagne (départage par un en-tête « dispo/présent »). Même principe pour les **postes souhaités** : toutes les colonnes « poste / souhait / Top 1-2-3 » dont le contenu mentionne des postes connus sont exploitées conjointement (reconnaissance par jetons : « Son », « Lumière », « Montage/Démontage », « Merch » → Merchandising, etc.).

Le mapping est toujours **vérifiable et modifiable** dans l'écran d'aperçu avant validation.

### 7.3 Reconnaissance des disponibilités

- **Colonne par jour** : valeur considérée « oui » si non vide et ne commençant pas par non/no/0/faux/absent (`truthy`).
- **Colonne textuelle** : normalisation (minuscules, accents retirés), recherche des noms de jours (`jeudi`, `vendredi`…) et des dates du festival (« 28/08 ») ; les jours trouvés sont ajoutés aux disponibilités. Exemple validé sur le fichier UOS 2026 : « Jeudi après midi (montage/démontage), Vendredi matin (montage/démontage), Lundi matin (montage/démontage) » → Jeudi, Vendredi, Lundi.

### 7.4 Lecture `.xlsx` native (sans bibliothèque)

```
1. lire le fichier en ArrayBuffer
2. zipEntries : parcourir le répertoire central du ZIP (signature 0x06054b50),
   pour chaque entrée : nom, méthode (0 = stocké, 8 = deflate), taille compressée, offset local
3. pour les fichiers utiles : décompression via DecompressionStream('deflate-raw')
4. xl/workbook.xml + xl/_rels/workbook.xml.rels → liste des feuilles (nom → chemin de fichier)
   si plusieurs feuilles : l'utilisateur choisit (boutons dans l'onglet Import)
5. xl/sharedStrings.xml → table des chaînes partagées (concaténation des <t> de chaque <si>)
6. feuille : pour chaque <row>, chaque <c> : colonne déduite de l'attribut r (réf. A1 → index),
   valeur selon le type t : "s" → chaîne partagée, "inlineStr" → <t> imbriqués, sinon → <v> brut
7. mêmes étapes 7.2–7.3 que le CSV
```

Limite assumée : les cellules au format date Excel arrivent en numéro de série brut ; sans impact (les colonnes exploitées sont textuelles).

## 8. Synchronisation d'équipe : protocole

**Backend.** Firebase Realtime Database ; tout l'état vit dans le nœud racine (`state.json`). Configuration locale : URL + clé secrète facultative (auth en paramètre d'URL), mémorisée dans `localStorage` (`uos-sync-cfg`).

**Écriture.** Toute sauvegarde locale (`save()`) programme un envoi après **900 ms d'anti-rebond** : `PUT state.json` du modèle complet, enrichi d'une étiquette `__sync = { by: <sessionId>, at: <horodatage> }`.

**Lecture.** Flux temps réel via `EventSource` : les événements `put` de chemin `/` sont traités. Sur erreur de flux : repli automatique sur interrogation toutes les **6 s**.

**Réception (`handleRemote`).**

1. retrait de l'étiquette `__sync` ; validation minimale de la forme (`days` et `volunteers` présents) ;
2. **écartement de l'écho** : si `__sync.by` correspond à la session locale, la mise à jour est ignorée (c'est notre propre écriture) ;
3. si l'état reçu est identique à l'état local : rien à faire ;
4. si l'utilisateur est en train de saisir (champ actif ou modale ouverte) : la mise à jour est **différée** et appliquée dès la fin de la saisie, avec notification ;
5. sinon : remplacement complet de l'état local + re-rendu.

**Première connexion.** Si la base contient des données différentes de la version locale, l'app demande : charger la base (écrase le local) ou envoyer le local (écrase la base).

**Cohérence.** Stratégie « dernier enregistreur gagnant » sur l'état complet. Les écritures étant déclenchées à la sauvegarde de chaque action, la fenêtre de collision est inférieure à la seconde ; le cloisonnement par onglets entre organisateurs supprime les collisions en pratique (cf. §13).

## 9. Formats d'export

Tous les exports CSV : encodage **UTF-8 avec BOM**, séparateur **`;`** (ouverture directe dans Excel français).

### uos-benevoles.csv
`Prénom ; Nom ; Email ; Téléphone ; Dispo <jour>… ; Créneaux affectés` — une ligne par bénévole, disponibilités Oui/Non par jour, affectations formatées « Jour Créneau (Poste) » séparées par ` | `.

### uos-planning.csv
`Jour ; Date ; Créneau ; Horaires ; Poste ; Bénévoles affectés ; Effectif ; Min ; Max` — une ligne par (jour × créneau × poste), y compris les cellules vides : idéal pour contrôle et impression.

### uos-fiches-benevoles.csv
`Prénom ; Nom ; Email ; Téléphone ; Affectations détaillées` — une ligne par bénévole, affectations formatées « Jour date · Créneau (horaires) : Poste » séparées par ` || `. Base des fiches de mission individuelles.

### uos-crew-sauvegarde.json
État complet (JSON indenté), restaurable depuis « Postes & créneaux → Restaurer une sauvegarde ». À faire avant toute manipulation risquée (réinitialisation, choix « écraser la base »).

## 10. Déroulé d'une édition (workflow orga)

1. **Avant l'ouverture des inscriptions** : paramétrer jours/créneaux/postes (§5.4), sauvegarde JSON de référence.
2. **Collecte** : diffuser le Google Form (question « Cases à cocher » : une option par jour + question « postes souhaités »).
3. **Fermeture des inscriptions** : importer l'export CSV, vérifier le mapping, contrôler les « sans disponibilité » signalés au tableau de bord, compléter à la main si besoin.
4. **Constitution du planning** : dispatch automatique (cible max), puis ajustements manuels par pôle ; les responsables corrigent en parallèle grâce à la synchro, chacun sur son périmètre.
5. **Diffusion** : export `uos-fiches-benevoles.csv` → envoi de la fiche à chaque bénévole ; export `uos-planning.csv` pour l'affichage et l'impression du jour J.
6. **Semaine du festival** : gérer les désistements directement dans le planning (le tableau de bord montre immédiatement les créneaux qui passent en sous-effectif).
7. **Après l'édition** : sauvegarde JSON d'archive ; les listes de bénévoles peuvent servir de base à l'édition suivante (import en mode « ajouter »).

## 11. Procédures d'exploitation et dépannage

| Situation | Procédure |
|---|---|
| Sauvegarder avant une opération risquée | Postes & créneaux → « Sauvegarde complète (JSON) » |
| Restaurer un état | Postes & créneaux → « Restaurer une sauvegarde » → choisir le JSON |
| Repartir de zéro | Postes & créneaux → « Réinitialiser l'application » (confirmation) |
| Le dispatch laisse des trous | vérifier que les bénévoles ont des disponibilités (tableau de bord), ou passer la cible sur « effectif minimum », ou augmenter manuellement ; les trous restants sont listés dans le bilan |
| Import : « aucune disponibilité reconnue » pour tout le monde | le mapping des jours est faux : dans l'aperçu, activer « Une colonne par jour » et cocher les bonnes colonnes, ou corriger la colonne textuelle |
| Excel : le téléphone perd son 0 initial | formater la colonne en « Texte » dans Excel avant export/import |
| La synchro n'envoie rien | vérifier l'URL (https://) et les règles Firebase ; l'onglet Synchro équipe affiche l'heure du dernier envoi réussi |
| Deux navigateurs divergent | F5 sur l'un des deux : au chargement, la synchro reprend l'état de la base (après confirmation) |
| Mettre à jour l'application | modifier `index.html` dans le dépôt (commit) : GitHub Pages redéploie en ~1 min ; le `localStorage` et la base Firebase des utilisateurs ne sont pas affectés |

## 12. Sécurité et confidentialité

**Nature des données.** L'application traite des données personnelles de bénévoles : nom, prénom, email, téléphone, disponibilités. Elles sont hébergées : (a) dans le navigateur de chaque organisateur, (b) dans la base Firebase si la synchro est activée, (c) dans les fichiers exportés.

**Points d'attention (association, RGPD).**

- Les règles Firebase recommandées (`.read`/`.write` publics) rendent la base lisible/écrivable par quiconque connaît l'URL. Deux parades : utiliser la clé secrète (champ prévu dans l'app) ou restreindre les règles ; dans tous les cas, **ne diffuser l'URL qu'aux organisateurs**.
- Ne jamais verser de données de santé (allergies, informations médicales) ni de commentaires sensibles dans les champs libres ; la question « restrictions médicales » du formulaire ne doit pas être importée dans l'outil.
- Droit d'accès/effacement : la suppression d'un bénévole dans l'app retire ses données de l'état local ; penser à purger la base Firebase (onglet Synchro → désactiver, puis vider le nœud) et les anciens exports après l'édition.
- Le dépôt GitHub public ne contient **aucune donnée de bénévole** (uniquement le code et la spécification) ; ne jamais committer d'export CSV ou de sauvegarde JSON dans le dépôt.

**Disponibilité.** En cas d'indisponibilité de GitHub Pages ou de Firebase, l'application reste fonctionnelle hors ligne (fichier local + dernières données du `localStorage`) ; les exports imprimés avant le festival constituent le plan B du jour J.

## 13. Limites connues et feuille de route

**Limites actuelles.**

- Conflits concurrents résolus par « dernier enregistreur gagnant » sur l'état complet : adapter l'organisation (un onglet par personne) plutôt que le logiciel.
- Pas d'authentification ni de droits différenciés par utilisateur.
- Pas de gestion des compétences (PSC1, permis, langues) ni des contraintes de repos entre deux jours.
- Pas d'envoi automatique de mails/notifications depuis l'app (les fiches s'exportent, l'envoi reste manuel).
- Granularité des disponibilités au **jour** près : les demi-journées déclarées dans le formulaire (ex. « Jeudi matin ») sont agrégées au niveau du jour.

**Feuille de route envisagée.**

1. Fiche de mission imprimable/PDF par bénévole (poste, horaires, consignes, contacts).
2. Gestion des compétences et filtrage du dispatch par compétence.
3. Suggestions de remplaçants sur désistement (bénévoles disponibles, non affectés, triés par pertinence).
4. Statistiques d'heures et historique multi-éditions (fidélisation des bénévoles).
5. Espace bénévole en lecture seule (page personnelle par lien secret).
6. Fusion d'états plus fine (fusion par entité plutôt que par état complet).

## 14. Glossaire

| Terme | Définition |
|---|---|
| Créneau | plage horaire quotidienne (ex. Soir 18h–00h30), identique sur tous les jours |
| Poste | mission à pourvoir sur un créneau (ex. Buvette), avec effectif min/max |
| Besoin | triplet (jour, créneau, poste) à couvrir |
| Couverture | ratio entre personnes affectées sur un créneau et son besoin minimal |
| Dispatch | affectation automatique des bénévoles aux besoins, selon R1–R6 |
| Sous-effectif | besoin dont l'effectif affecté est strictement inférieur au minimum |
| Base partagée | Firebase Realtime Database référencée dans l'onglet Synchro équipe |
| Session | instance de l'application ouverte dans un navigateur ; son `sessionId` sert à écarter les échos de synchronisation |

---

*Document maintenu avec le code : toute évolution de `index.html` doit être répercutée ici (sections 4, 6, 7, 8, 9 notamment).*