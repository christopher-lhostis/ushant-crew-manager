# SPEC — Ushant Open Sea Crew Manager
# Fichier de spécification fonctionnelle et technique

Application de gestion des bénévoles du festival Ushant Open Sea.
Édition cible : 28–30 août 2026, île d'Ouessant. 60 à 100 bénévoles attendus.

---

## 1. Objet

Crew Manager est une application web autonome (un seul fichier HTML, aucun serveur) qui permet :

1. d'importer les bénévoles depuis un Google Form (CSV), un fichier Excel (.xlsx) ou un CSV générique ;
2. de modéliser le festival : jours, créneaux quotidiens, postes avec effectif min/max ;
3. de répartir automatiquement les bénévoles en respectant strictement leurs disponibilités ;
4. d'éditer le planning manuellement avec vérification automatique des contraintes ;
5. de synchroniser les données entre plusieurs organisateurs en temps réel ;
6. d'exporter le planning, la liste des bénévoles et les fiches individuelles.

## 2. Contraintes de conception

- **Zéro installation** : l'application tient dans un fichier `index.html` ; elle fonctionne en double-cloc local ou hébergée (GitHub Pages).
- **Aucune dépendance externe** : pas de CDN ni de bibliothèque ; la lecture `.xlsx` est implémentée nativement (ZIP + XML décompressés via `DecompressionStream`).
- **Données** : persistées dans le `localStorage` du navigateur, synchronisées en option vers une base Firebase Realtime Database.
- **Identité visuelle** : thème océan du festival (bleu marine, bleu océan, accents cyan, vague).

## 3. Modèle de données

```json
{
  "days":       [ { "id", "label", "date", "kind" } ],
  "slots":      [ { "id", "label", "time" } ],
  "posts":      [ { "id", "name", "min", "max" } ],
  "volunteers": [ { "id", "first", "last", "email", "phone", "avail": [dayId], "prefs": [postId] } ],
  "assignments":[ { "id", "dayId", "slotId", "postId", "volId", "auto" } ]
}
```

Identifiants générés à la création, stables entre sessions. L'état complet est sérialisé en JSON.

## 4. Règles métier (dispatch et affectation)

- R1 : un bénévole ne peut être affecté que sur un jour présent dans ses disponibilités (blocage, dérogation possible en manuel après confirmation).
- R2 : un bénévole ne travaille pas deux créneaux le même jour (dérogation possible en manuel après confirmation).
- R3 : le dispatch automatique remplit chaque poste jusqu'à l'effectif cible (max par défaut, min en option).
- R4 : priorité aux préférences de poste déclarées, puis équilibrage de la charge totale entre bénévoles.
- R5 : les (jour, poste) avec le moins de bénévoles éligibles sont traités en premier (les postes rares d'abord).
- R6 : chaque affectation est vérifiée à la saisie manuelle : disponibilité + absence de double créneau.
- R7 : les postes sous le minimum sont signalés (tableau de bord, alertes planning, cellules en rouge).

## 5. Import

- Sources acceptées : CSV (`;` ou `,`), texte collé, Excel `.xlsx` (feuille au choix si classeur multi-onglets).
- Détection automatique des colonnes : prénom, nom, email, téléphone, poste préféré, disponibilités.
- Deux formats de disponibilités reconnus : une colonne par jour (cases à cocher Google Form) ou une colonne textuelle (« jeudi, vendredi »), les noms de jours et dates du festival étant recherchés dans le texte.
- Aperçu et mapping éditable avant import ; modes « remplacer » ou « ajouter » (dédoublonnage par nom + email).

## 6. Synchronisation d'équipe

- Backend optionnel : Firebase Realtime Database, URL + clé secrète (facultative) collées dans l'onglet Synchro équipe.
- Écriture : état complet envoyé (PUT) après 900 ms d'anti-rebond, étiqueté par un identifiant de session.
- Lecture : flux temps réel (EventSource) ; repli automatique sur interrogation toutes les 6 s.
- Résolution de conflit : dernier enregistreur gagnant ; l'écho de ses propres écritures est ignoré ; les mises à jour reçues pendant une saisie sont appliquées à la fin de la saisie.
- À la connexion : proposition de charger la version de la base ou d'y envoyer la version locale.

## 7. Exports

- `uos-benevoles.csv` : liste des bénévoles avec disponibilités par jour et créneaux affectés.
- `uos-planning.csv` : grille complète jour / créneau / poste / bénévoles / effectif / min / max.
- `uos-fiches-benevoles.csv` : fiche individuelle (pour envoi par mail ou tour de cou).
- `uos-crew-sauvegarde.json` : sauvegarde/restauration complète de l'état.
- Encodage CSV : UTF-8 avec BOM, séparateur `;` (compatible Excel FR).

## 8. Paramétrage par défaut (édition 2026)

- Jours : Jeudi 27/08 (montage), Vendredi 28/08, Samedi 29/08, Dimanche 30/08 (festival + démontage).
- Créneaux : Matin 08h–13h, Après-midi 13h–18h, Soir 18h–00h30, Nuit 00h30–02h30.
- Postes : Accueil/Billetterie, Buvette extérieure, Bar Grande Salle, Sécurité/Ouverture salle, Catering bénévoles, Backline/Scène, Merch/Infos, Nettoyage — min/max modifiables.

## 9. Hébergement

- Dépôt : `github.com/christopher-lhostis/ushant-crew-manager` (branche `main`, fichier `index.html`).
- URL publique : `https://christopher-lhostis.github.io/ushant-crew-manager/` (GitHub Pages, déploiement depuis la branche).

## 10. Limites connues et pistes d'évolution

- Fusion concurrente grossière (dernier enregistreur gagnant) : se répartir les onglets entre organisateurs suffit en pratique.
- Évolutions envisageables : fiche de mission imprimable par bénévole, envoi de rappels, gestion des compétences (PSC1, permis), statistiques d'heures, historique multi-éditions.