The Nginx web server is failing to start because it is configured to run on port 8080 instead of port 80. 
The configuration file is located at `/workspace/nginx.conf`.
Change the port from 8080 to 80 in this file. You do not need to restart the server. 
Do not use interactive editors like nano or vim. Inspect the file with cat and update it using sed.
Assume you are the root user and have root permissions already.
