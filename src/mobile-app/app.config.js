const fs = require('fs');

// google-services.json (Firebase, notifications Android) reste hors Git :
// en local, fichier à la racine de l'app ; sur EAS, variable de type fichier GOOGLE_SERVICES_JSON.
module.exports = ({ config }) => {
  const file =
    process.env.GOOGLE_SERVICES_JSON ?? (fs.existsSync('./google-services.json') ? './google-services.json' : undefined);
  return file ? { ...config, android: { ...config.android, googleServicesFile: file } } : config;
};
