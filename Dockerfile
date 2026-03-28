FROM ollama/ollama

WORKDIR /root

COPY requirements.txt ./

RUN apt update 
RUN apt-get install -y python3 python3-pip vim git
RUN pip install --break-system-packages -r requirements.txt

COPY . .
RUN chmod +x entrypoint.sh docker-startup

EXPOSE 8501
EXPOSE 11434
ENTRYPOINT ["./entrypoint.sh"]
