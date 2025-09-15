async function askQuestion() {
    const query = document.getElementById('query').value;
    const resDiv = document.getElementById('response');
    resDiv.innerHTML = "Thinking...";

    const response = await fetch('/ask', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({query: query})
    });

    const data = await response.json();
    resDiv.innerHTML = `<h3>Answer:</h3><p>${data.answer}</p>
                        <h4>Retrieved Data:</h4><pre>${JSON.stringify(data.data, null, 2)}</pre>`;
}
