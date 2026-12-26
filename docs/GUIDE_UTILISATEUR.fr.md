# Guide Utilisateur Complet — LumenForge (`v3.0.0`)

Bienvenue ! Vous n'avez **aucune** connaissance à avoir en protocole Matter, en traitement audio (DSP), en Linux ou en programmation pour profiter de LumenForge. Ce guide explique chaque fonction en langage clair, de l'installation jusqu'à la désinstallation propre.

---

Pour le **Relais entre les pièces** et les autres effets spatiaux, assignez les éclairages sélectionnés à vos **pièces** dans Home Assistant, par exemple Entrée ou Salon. La pièce de l’entité a priorité sur celle de l’appareil. Chaque lumière sans pièce joue individuellement. L’onglet **Avancé** de LumenStudio indique le nombre de pièces et de lumières sans pièce. [Pièces dans Home Assistant](https://www.home-assistant.io/docs/organizing/areas/)

Dans **Effets**, choisissez la palette, la luminosité, la vitesse et le contraste
lumineux. Le contraste règle l’écart entre les passages clairs et sombres.
À zéro, les couleurs continuent à tourner avec une luminosité uniforme.
La **Spirale hypnotique** combine un point lumineux mobile et des fondus
respiratoires. Quand toutes les lumières appartiennent à la même pièce, le
**Relais entre les pièces** anime leurs couleurs et leur luminosité ensemble.

## 1. Comment LumenForge fonctionne (en mots simples)

La plupart des effets lumineux envoient des dizaines d'ordres bruts par seconde à vos ampoules. Sur **Matter** (où chaque message Wi-Fi ou Thread est chiffré pour protéger votre maison), envoyer trop de commandes brutes ralentit le réseau et donne des saccades.

**LumenForge travaille différemment, comme un chef d'orchestre :**

1. **Écoute 100% locale dans la RAM :** Votre navigateur (`AudioWorklet`) ou votre PC Linux extrait uniquement le rythme (BPM), les basses, les aigus et la confiance rythmique. **Aucun enregistrement audio n'est sauvegardé ni envoyé sur Internet.**
2. **Calcul des délais (`LumenClock`) :** Il compense le temps de trajet entre le haut-parleur, le réseau et chaque ampoule. Un seul curseur compréhensible permet d'ajuster si *« Mes lumières semblent en avance / en retard sur la musique »*.
3. **Couleurs fidèles à l'œil humain (`OKLab / OKLCH`) & fondu interne :** LumenForge filtre les micro-variations invisibles et confie à **la puce électronique de chaque ampoule Matter** le soin d'exécuter des fondus fluides en natif (`TransitionTime`).
4. **Exploitation maximale de `matter.js` :**
   - En mode **Matter Native**, la luminosité et la couleur partent dans un **seul paquet groupé (`batched_device_commands`)** au lieu de deux messages séparés (`50%` de requêtes WebSocket en moins quand les deux changent).
   - Chaque ampoule dispose de sa propre boîte à 1 place (« dernier gagnant ») et une ampoule lente ne freine jamais les autres.
   - En passage calme ou incertain, LumenForge glisse doucement au lieu d'inventer des flashs. Le limiteur photosensible facultatif atténue les changements rapides. Les effets peuvent encore clignoter. Laissez les animations éteintes en présence de personnes sensibles aux flashs. [Epilepsy Foundation](https://www.epilepsy.com/what-is-epilepsy/seizure-triggers/photosensitivity)

---

## 2. Prérequis et Compatibilité Rapide

- **Home Assistant :** `2024.12+` (vérifié sur `2026.12.2`). Fonctionne sur tout Home Assistant en mode *Universal*, et exploite `batched_device_commands` en mode *Matter Native* sur `matterjs-server` Schema `>= 14` (`matter-server/1.6.1`, `matter.js/0.18.1`).
- **Ampoules :** Ampoules couleur avec transitions (ex. Tapo), ampoules température de blanc (CT) ou blanches dimmables. Les interrupteurs/relais mécaniques sont protégés contre le clignotement.
- **Zéro nuage & zéro LLM obligatoire :** Fonctionne 100% hors-ligne (sans Internet et sans Ollama).

---

## 3. Installation pas à pas

### Option A — Via HACS (Dépôt personnalisé)
1. Dans Home Assistant : **HACS -> Intégrations -> menu 3 points -> Dépôts personnalisés**.
2. Ajoutez `https://github.com/lotus-z-dev/LumenForge` (catégorie **Intégration**).
3. Téléchargez **LumenForge** et redémarrez Home Assistant.

### Option B — Installation manuelle
1. Copiez `custom_components/ai_music_lights/` dans `/config/custom_components/ai_music_lights/`.
2. Copiez `www/ai-music-lights-card.js`, `www/lumen-dsp-core.js` et `www/lumen-dsp-worklet.js` dans `/config/www/`.
3. Redémarrez Home Assistant.

---

## 4. Configuration initiale & Assistant en 11 étapes

1. Allez dans **Paramètres -> Appareils et services -> Ajouter une intégration -> LumenForge**.
2. Choisissez vos **Lumières Matter**, vos lecteurs média optionnels, et (si vous utilisez NIX-SOC ou une alarme) vos entités de préemption sécurité (laissez vide sinon).
3. Sur votre tableau de bord, ajoutez la carte personnalisée :
   ```yaml
   type: custom:ai-music-lights-card
   ```
4. Ouvrez l'onglet **Assistant** (**11 étapes**) : appuyez une fois sur **Calibrer 3 s**, puis choisissez votre source audio (**Audio Onglet / PC** ou **Micro Pièce 100% Local**).

---

## 5. Guide de chaque paramètre réglable

| Paramètre | Ce qu'il fait | Pourquoi il existe | Valeur recommandée | Quand le modifier | Conséquences si extrême | Revenir par défaut |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Marche / Arrêt** | Active ou coupe la chorégraphie. | Reprendre un éclairage normal instantanément. | `Activé` en séance | Coupez après l'écoute. | Aucune ; restaure la scène précédente (sauf alerte sécurité). | Réactivez. |
| **Spectacle Live** | Lance les effets sans attendre qu'un lecteur média annonce une lecture. | Utile avec une platine externe ou comme ambiance. | `Désactivé` | Activez si vous jouez du son hors lecteurs HA. | Les ampoules restent animées jusqu'à arrêt manuel. | Désactivez. |
| **Ambiance / Effet** | Choisit le style (`Flux Ambiant`, `Aurore`, `Flux Harmonique`, `Vagues Couleur`, `Basses Fluides`, etc.). | Adapter la douceur ou le punch au genre musical. | `ai_director` (Auto) | `Aurore`/`Détente` le soir, `Concert Drop` en soirée. | Les effets rapides peuvent produire des flashs ou de forts contrastes. | Remettez `ai_director`. |
| **Palette** | Force un jeu de couleurs (`aurora`, `cyberpunk`, `inferno`, etc.). | Harmoniser avec votre salon. | `ai_auto` | Si vous voulez une teinte fixe. | Purement esthétique. | Remettez `ai_auto`. |
| **Intensité (`%`)** | Luminosité maximale autorisée (`10–100%`). | Éviter d'éblouir la nuit. | `95%` | Baissez à `40–60%` en soirée. | À `10%`, le contraste des battements devient très discret. | Bouton **Réinitialiser** (`95%`). |
| **Vitesse (`x`)** | Accélère ou ralentit les mouvements lents (`0.5x–2.5x`). | Ajuster le dynamisme visuel. | `1.0x` | `0.7x` calme / `1.4x` dynamique. | Trop rapide sollicite davantage le budget Matter. | **Réinitialiser** (`1.0x`). |
| **Limiteur photosensible** | Atténue les changements rapides de luminosité et de couleur. | Réduire les variations brusques. | Désactivé à la première installation, conservé actif lors de la mise à niveau. | Interrupteur sous **Avancé** pour la session. | Les ampoules peuvent encore clignoter. | Réglez la valeur au démarrage dans les options. |
| **Budget Matter (`cmd/s`)** | Budget de l’ordonnanceur (`8–80`). | Protéger votre réseau Wi-Fi/Thread contre la congestion. | `40 cmd/s` | Baissez à `14–18` sur petit routeur Wi-Fi ou Thread pur ; gardez `28–35` en Wi-Fi solide. | Trop haut augmente la latence (`P95`) ; trop bas ralentit les vagues. | Options → `40`. |
| **Calage musical (`ms`)** | Décale le timing lumineux (`-250` à `+250 ms`). | Compenser un léger décalage d'enceinte Bluetooth ou Wi-Fi. | `0 ms` | **Lumières en retard -> glissez vers `-` (gauche).** **Lumières en avance -> glissez vers `+` (droite).** | Valeur extrême désynchronise le battement. | **Réinitialiser** (`0 ms`). |
| **Profil de performance** | `eco`, `balanced`, `quality`, ou `adaptive`. | Adapter la charge selon la puissance de votre serveur HA. | `adaptive` | `eco` sur petit Raspberry Pi. | Jamais aucune baisse de sécurité ! | **Réinitialiser** (`adaptive`). |
| **Mode Transport Matter** | `auto`, `universal`, `matter_native`, `research`. | Active le regroupement natif `batched_device_commands` avec un serveur Matter compatible. | `auto` | Hors boucle locale, utilisez `wss://` avec un certificat de confiance. `ws://` est réservé à la boucle locale. | Repli en mode Universal si la connexion est indisponible. | Remettez `auto`. |
| **Garde Sécurité (NIX-SOC)** | Interrompt immédiatement les lumières sur alerte sécurité. | Donner la priorité absolue aux alertes critiques. | `Activé` | Laissez activé si vous avez des entités de préemption. | Fail-closed : si le capteur est `unknown`/`unavailable`, la séance reste en pause. | Activé par défaut. |
| **Ollama IA locale** | Assistant optionnel de palettes créatives. | Suggérer des couleurs d'ambiance selon le titre (jamais de BPM). | **Désactivé** | Seulement si vous avez un Ollama local déjà actif. | Sans Ollama, tout fonctionne à 100% déterministe. | Décochez `ollama_enabled`. |

---

## 6. Transparence honnête sur les sources audio

Aucun site web ne peut lire secrètement le son qui joue sur un autre appareil ou un haut-parleur fermé :
- **Audio Onglet / PC (sans micro) :** Idéal sur **Chromium / Chrome / Edge sur ordinateur**. Indisponible sur navigateur Android/iOS (limite technique des navigateurs mobiles).
- **Micro Pièce (100% local) :** Fonctionne sur téléphone/tablette via HTTPS (`Tailscale` ou TLS local). Le son reste dans la RAM du téléphone.
- **Pont Linux (`clients/linux_audio_bridge.py`) :** Écoute la sortie système PipeWire/PulseAudio (`.monitor` uniquement, ne capture jamais un micro par accident).
- **Google Cast / enceintes connectées fermées :** Ces appareils n'exposent pas leur flux audio brut ; utilisez le **Micro local** près de l'enceinte ou jouez via Chromium PC / Linux.

---

## 7. Foire aux questions, Sauvegarde, Mise à jour & Désinstallation

- **Dépannage rapide :** En mode **Laboratoire**, vous pouvez voir la latence réelle (`P50/P95`), l'état du verrou BPM et télécharger un rapport anonymisé (aucun nom d'appareil ni secret n'y figure).
- **Sauvegarde & Mise à jour :** Faites une sauvegarde Home Assistant avant mise à jour ; après copie des nouveaux fichiers, rechargez le navigateur sans cache (`Ctrl+Shift+R`) pour charger `lumen-dsp-worklet.js?v=3.0.0`.
- **Restauration / Désinstallation complète :**
  1. Supprimez la carte `custom:ai-music-lights-card` du tableau de bord.
  2. Dans **Paramètres -> Appareils et services -> LumenForge**, cliquez sur **Supprimer**.
  3. Effacez `/config/custom_components/ai_music_lights/` et les 3 fichiers JS dans `/config/www/`, puis redémarrez Home Assistant.
