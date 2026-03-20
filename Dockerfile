FROM apify/actor-python:3.11

WORKDIR /usr/src/app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
RUN playwright install --with-deps
RUN playwright install --with-deps

COPY src ./src
COPY .actor ./.actor

CMD ["python", "-m", "src"]
