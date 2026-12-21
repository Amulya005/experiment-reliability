import React from 'react';
import ReactDOM from 'react-dom/client';
import Pages from './Pages';
import App from './App';
import './styles.css';

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>{import.meta.env.MODE === 'pages' ? <Pages /> : <App />}</React.StrictMode>,
);
