# LumenForge — Moteur de Visualisation Musicale Temps Réel pour Matter (`v3.1.0`)

**Un moteur d'analyse audio locale et de chorégraphie lumineuse sans aucun nuage (zéro cloud), conçu de A à Z pour respecter votre vie privée et exploiter `matter.js` et vos ampoules Matter intelligentes à leur pleine capacité.**

[English Version](README.md) · [Démarrage Rapide (5 min)](QUICK_START.md) · [Guide Utilisateur Complet (FR)](docs/GUIDE_UTILISATEUR.fr.md) · [Comment Matter.js est exploité (FR/EN)](docs/MATTER_PROTOCOL.md)

---

LumenStudio propose **Auto**, **Marée de couleurs**, **Relais entre les pièces**, **Percussions**, **Contrepoint chromatique** et **Cinéma**. Les ampoules jouent les transitions entre les cibles transmises. Le bouton d’arrêt vide la file de commandes et écarte la scène sauvegardée. Une ampoule éteinte de l’extérieur reste à l’écart du spectacle en cours.

## Comment ça fonctionne (explication simple et sans jargon)

La plupart des logiciels de « lumières musicales » crient des dizaines d'ordres bruts par seconde à vos ampoules (« mets-toi rouge tout de suite ! », « mets-toi bleu ! »). Avec le protocole **Matter**, chaque ordre est chiffré pour votre sécurité : si un logiciel crie trop vite, les ampoules s'engorgent, saccadent ou décrochent du Wi-Fi.

**LumenForge agit plutôt comme un vrai chef d'orchestre :**

1. **Écouter localement sans jamais enregistrer (`LumenDSP` + `NeuralBeat`) :**  
   Tout se passe directement dans la mémoire vive (RAM) de votre navigateur (`AudioWorklet`) ou de votre PC Linux. Aucune note de musique et aucune conversation ne quitte votre appareil. Le moteur mesure le vrai rythme (BPM), l'énergie des basses/aigus, les changements d'accords et un **indice de confiance**. S'il y a un passage calme ou du silence, il évite d'inventer des flashs artificiels.
2. **Compenser les délais de trajet (`LumenClock`) :**  
   Entre le moment où le son sort du haut-parleur et le moment où l'ampoule s'allume, il y a quelques dizaines de millisecondes de trajet (audio -> réseau -> serveur Matter -> ampoule). LumenClock mesure chaque étage pour anticiper le battement au bon moment. Et dans l'interface, vous n'avez besoin d'aucune notion mathématique : un simple curseur dit en langage clair *« Mes lumières semblent en avance / en retard sur la musique »*.
3. **Peindre avec des couleurs fidèles à l'œil humain et laisser l'ampoule glisser (`LumenRender` + `LumenPredict`) :**  
   Au lieu de calculer les couleurs en RGB mécanique, LumenForge travaille en **OKLab / OKLCH** (calibré sur la vision humaine). Il filtre les micro-variations invisibles (`75.8%` de trames inutiles éliminées en simulation) et envoie à l'ampoule une **durée de transition native (`TransitionTime`)** : c'est la puce électronique à l'intérieur de l'ampoule qui réalise le fondu ultra-fluide à 60–120 images par seconde.
4. **Parler le langage exact de `matter.js` (`MatterNativeBridge` + `MatterHyperScheduler`) :**
   - **Deux ordres dans une seule enveloppe (`batched_device_commands`) :** Sur `matterjs-server` Schema 14/15 (`matter.js/0.18.1`), changer la luminosité *et* la couleur coûte normalement 2 requêtes chiffrées. En mode natif, LumenForge regroupe les deux dans un **seul `InvokeRequest` atomique** (`50.0%` d'invocations WebSocket économisées en test protocolaire).
   - **Respect strict de la carte d'identité (`FeatureMap`) :** LumenForge vérifie ce que chaque ampoule supporte réellement (ex. transitions matérielles `LevelControl`, couleurs HS/XY/Température, absence d'`EnhancedHue` sur certains modèles) avant de construire ses commandes.
   - **Boîte à 1 place (« dernier gagnant ») et isolation des ampoules lentes :** Chaque ampoule a sa propre file d'attente à 1 place vidée *après* l'obtention d'un jeton réseau, avec date d'expiration. Une ampoule plus lente ne bloque jamais les autres.
   - **Préemption NIX-SOC.** Une alerte configurée bloque les animations, interrompt la calibration et la restauration locales, et demande l’arrêt des transitions aux ampoules Matter natives connectées.
   - **Limiteur photosensible.** Ce réglage facultatif atténue les changements rapides de luminosité et de couleur. Les effets peuvent encore clignoter. Laissez les animations éteintes en présence de personnes sensibles aux flashs. [Epilepsy Foundation](https://www.epilepsy.com/what-is-epilepsy/seizure-triggers/photosensitivity)

---

## Maturité honnête des fonctionnalités

- **Stable (vérifié hors-ligne sur tests unitaires et simulations) :** Fondations sécurité & ordonnanceur (Phase 1), Moteur audio DSP + NeuralBeat sans dépendances tierces (Phase 2), Horloge musicale `LumenClock` (Phase 3), Rendu OKLab/OKLCH + optimiseur prédictif (Phase 4), Profilage matériel local & gouverneur adaptatif `eco/balanced/quality/adaptive` (Phase 8), Interface `LumenStudio` 3 niveaux + assistant 11 étapes EN/FR (Phase 9).
- **Expérimental (schéma serveur vérifié en direct, mesures optiques sur ampoules physiques à venir) :** Mode `Matter Native` sur `matter-server/1.6.1 (matter.js/0.18.1)` Schema 15 (Phase 5) et gestionnaire `Groupcast` avec repli automatique en unicast tant que le serveur n'expose pas de commande multicast WebSocket dédiée (Phase 6).
- **Reporté (non implémenté volontairement) :** Toute infrastructure cloud communautaire reste reportée dans [ROADMAP.md](ROADMAP.md) pour préserver le fonctionnement 100% local.

---

## Politique de zéro dépendance et Licence

- **Minimum absolu de librairies :** `"requirements": []` dans `manifest.json`. Tout le DSP, la synchronisation temporelle, la colorimétrie OKLab/OKLCH et les clients WebSocket utilisent exclusivement la bibliothèque standard Python et les API natives du navigateur ([sbom.spdx.json](sbom.spdx.json)).
- **Licence :** Régi par [LICENSE](LICENSE) (*LumenForge Source-Available Noncommercial & Domestic Use License v1.0*, `lotus-z-dev`) — ouvert à l'audit, à l'usage domestique personnel et au partage non commercial ; toute exploitation commerciale est interdite sans accord écrit préalable, et les contributions partagées suivent la Section 4 ([CONTRIBUTING.md](CONTRIBUTING.md)).
