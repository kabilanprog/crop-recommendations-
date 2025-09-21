\
        async function postJSON(url, data) {
          const res = await fetch(url, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(data)});
          return res.json();
        }

        document.addEventListener('DOMContentLoaded', () => {
          const recBtn = document.getElementById('get-recommendation');
          if (recBtn) {
            recBtn.addEventListener('click', async () => {
              const data = {
                location: document.getElementById('location').value,
                soil_type: document.getElementById('soil_type').value,
                season: document.getElementById('season').value,
                land_size: document.getElementById('land_size').value,
                budget: document.getElementById('budget').value,
                experience: document.getElementById('experience').value
              };
              const box = document.getElementById('recommendation-box');
              box.innerHTML = '<div class=\"spinner-border\" role=\"status\"><span class=\"visually-hidden\">Loading...</span></div>';
              try {
                const res = await postJSON('/api/recommend', data);
                if (res.success) {
                  box.innerHTML = `<div class=\"card p-3\"><h5>Recommended crops</h5><ul>${res.recommendations.map(r => `<li>${r}</li>`).join('')}</ul></div>`;
                } else {
                  box.innerHTML = `<div class=\"text-danger\">Error getting recommendation</div>`;
                }
              } catch (e) {
                box.innerHTML = `<div class=\"text-danger\">Network error</div>`;
              }
            });
          }

          const detectBtn = document.getElementById('detect-btn');
          if (detectBtn) {
            detectBtn.addEventListener('click', async () => {
              const input = document.getElementById('disease-image');
              if (!input.files || !input.files[0]) { alert('Please choose an image'); return; }
              const formData = new FormData();
              formData.append('image', input.files[0]);
              const resultDiv = document.getElementById('disease-result');
              resultDiv.innerHTML = 'Detecting...';
              try {
                const res = await fetch('/api/detect', { method: 'POST', body: formData });
                const json = await res.json();
                if (json.success) {
                  resultDiv.innerHTML = `<strong>${json.result}</strong><br/>Saved: ${json.filename}`;
                } else {
                  resultDiv.innerHTML = `<span class=\"text-danger\">${json.error || 'Detection failed'}</span>`;
                }
              } catch (e) {
                resultDiv.innerHTML = `<span class=\"text-danger\">Network error</span>`;
              }
            });
          }

          const chatSend = document.getElementById('chat-send');
          if (chatSend) {
            chatSend.addEventListener('click', async () => {
              const input = document.getElementById('chat-input');
              const lang = document.getElementById('chat-language').value;
              if (!input.value.trim()) return;
              appendChat('You', input.value);
              const message = input.value;
              input.value = '';
              try {
                const res = await postJSON('/api/chat', { message, language: lang });
                if (res.success) {
                  appendChat('Bot', res.reply);
                  speakText(res.reply, lang);
                }
              } catch (e) {
                appendChat('Bot', 'Network error');
              }
            });
          }
        });

        function appendChat(who, text) {
          const box = document.getElementById('chat-box');
          if (!box) return;
          const el = document.createElement('div');
          el.className = 'mb-2';
          el.innerHTML = `<strong>${who}:</strong> ${text}`;
          box.appendChild(el);
          box.scrollTop = box.scrollHeight;
        }

        function speakText(text, lang) {
          if (!('speechSynthesis' in window)) return;
          const utter = new SpeechSynthesisUtterance(text);
          if (lang === 'tamil') utter.lang = 'ta-IN';
          else if (lang === 'hindi') utter.lang = 'hi-IN';
          else utter.lang = 'en-US';
          speechSynthesis.speak(utter);
        }
